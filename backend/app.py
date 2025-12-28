#!/usr/bin/env python3
import os
import time
import secrets
import hmac
from datetime import datetime
from typing import Optional

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

import pymysql
import pymssql

load_dotenv()

APP_NAME = os.getenv("APP_NAME", "EOrder Sync Console")
TOKEN_TTL_SECONDS = int(os.getenv("TOKEN_TTL_SECONDS", "3600"))
ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "http://localhost:5173").split(",")

app = FastAPI(title=APP_NAME)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in ALLOWED_ORIGINS if o.strip()],
    allow_credentials=True,
    allow_methods=["*"] ,
    allow_headers=["*"] ,
)

TOKENS = {}


class LoginRequest(BaseModel):
    usercode: str
    password: str


class SupplierCheckRequest(BaseModel):
    supplier_code: Optional[str] = None
    eorder_id: Optional[int] = None
    check_only: bool = True


class SupplierMapRequest(BaseModel):
    eorder_id: int
    grasp_id: str


def get_mysql_conn():
    return pymysql.connect(
        host=os.getenv("MYSQL_HOST"),
        port=int(os.getenv("MYSQL_PORT", 3306)),
        user=os.getenv("MYSQL_USER"),
        password=os.getenv("MYSQL_PASS"),
        db=os.getenv("MYSQL_DB"),
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=False,
    )


def get_mssql_conn():
    return pymssql.connect(
        server=os.getenv("MSSQL_HOST"),
        port=int(os.getenv("MSSQL_PORT", 1433)),
        user=os.getenv("MSSQL_USER"),
        password=os.getenv("MSSQL_PASS"),
        database=os.getenv("MSSQL_DB"),
    )


def fetch_login_user(mssql_conn, usercode):
    sql = os.getenv(
        "LOGIN_SQL",
        "SELECT lu.usercode, emp.fullname, lu.password "
        "FROM loginuser lu "
        "INNER JOIN employee emp ON lu.etypeid = emp.typeid "
        "WHERE lu.deleted = 0 AND lu.usercode = %s",
    )
    params = (usercode,)
    with mssql_conn.cursor(as_dict=True) as cur:
        cur.execute(sql, params)
        return cur.fetchone()


def fetch_customer_by_code(mysql_conn, code=None, eorder_id=None):
    if eorder_id is not None:
        sql = "SELECT ID, customer_code, customer_name FROM xo_customer WHERE ID=%s"
        params = (eorder_id,)
    else:
        sql = "SELECT ID, customer_code, customer_name FROM xo_customer WHERE customer_code=%s"
        params = (code,)
    with mysql_conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchone()


def fetch_sync_by_eorder(mysql_conn, eorder_id):
    sql = "SELECT * FROM sync_key_map WHERE TABLE_KEY='CUSTOMER_INFO' AND EORDER_ID=%s"
    params = (eorder_id,)
    with mysql_conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchone()


def fetch_pending(mysql_conn, limit: Optional[int] = None):
    sql = (
        "SELECT sk.EORDER_ID AS eorder_id, xc.customer_code, xc.customer_name "
        "FROM sync_key_map sk "
        "LEFT JOIN xo_customer xc ON sk.EORDER_ID = xc.ID "
        "WHERE sk.TABLE_KEY = 'CUSTOMER_INFO' AND (sk.GRASP_ID IS NULL OR sk.GRASP_ID = '')"
        "ORDER by sk.OPREA_TIME DESC"
    )
    params = []
    if limit is not None and limit > 0:
        sql += " LIMIT %s"
        params.append(int(limit))
    with mysql_conn.cursor() as cur:
        if params:
            cur.execute(sql, params)
        else:
            cur.execute(sql)
        return cur.fetchall()


def find_btype(mssql_conn, usercode, fullname):
    sql = "SELECT typeId, userCode, FullName FROM btype WHERE userCode=%s AND FullName=%s"
    params = (usercode, fullname)
    with mssql_conn.cursor(as_dict=True) as cur:
        cur.execute(sql, params)
        return cur.fetchone()


def fetch_btypes_by_code(mssql_conn, usercode):
    sql = "SELECT typeId, userCode, FullName FROM btype WHERE userCode=%s"
    params = (usercode,)
    with mssql_conn.cursor(as_dict=True) as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def update_sync_map(mysql_conn, eorder_id, grasp_id, success, msg):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    sync_status = 1 if success else 0
    sql = (
        "UPDATE sync_key_map "
        "SET GRASP_ID=%s, sync_status=%s, oprea_time=%s, result_msg=%s "
        "WHERE TABLE_KEY='CUSTOMER_INFO' AND EORDER_ID=%s"
    )
    with mysql_conn.cursor() as cur:
        cur.execute(sql, (grasp_id, sync_status, now, msg, eorder_id))
    mysql_conn.commit()


def constant_time_equals(a, b):
    if a is None or b is None:
        return False
    return hmac.compare_digest(str(a), str(b))


def require_auth(request: Request):
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing token")
    token = auth.split(" ", 1)[1].strip()
    info = TOKENS.get(token)
    if not info:
        raise HTTPException(status_code=401, detail="Invalid token")
    if info["exp"] < time.time():
        TOKENS.pop(token, None)
        raise HTTPException(status_code=401, detail="Token expired")
    return info


@app.get("/api/health")
def health():
    return {"ok": True, "service": APP_NAME}


@app.post("/api/auth/login")
def login(req: LoginRequest):
    mssql_conn = None
    try:
        mssql_conn = get_mssql_conn()
        user = fetch_login_user(mssql_conn, req.usercode)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"MSSQL error: {e}")
    finally:
        try:
            if mssql_conn:
                mssql_conn.close()
        except Exception:
            pass
    if not user or not constant_time_equals(req.password, user.get("password")):
        raise HTTPException(status_code=401, detail="Invalid credentials")

    token = secrets.token_urlsafe(32)
    TOKENS[token] = {
        "usercode": user.get("usercode"),
        "fullname": user.get("fullname"),
        "exp": time.time() + TOKEN_TTL_SECONDS,
    }
    return {
        "token": token,
        "usercode": user.get("usercode"),
        "fullname": user.get("fullname"),
        "expires_in": TOKEN_TTL_SECONDS,
    }


@app.get("/api/suppliers/pending")
def supplier_pending(request: Request, limit: Optional[int] = None):
    require_auth(request)
    mysql_conn = None
    try:
        mysql_conn = get_mysql_conn()
        rows = fetch_pending(mysql_conn, limit=limit)
        return {"items": rows, "count": len(rows)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Server error: {e}")
    finally:
        try:
            if mysql_conn:
                mysql_conn.close()
        except Exception:
            pass


@app.post("/api/suppliers/map")
def supplier_map(req: SupplierMapRequest, request: Request):
    require_auth(request)
    mysql_conn = None
    try:
        mysql_conn = get_mysql_conn()
        cust = fetch_customer_by_code(mysql_conn, eorder_id=req.eorder_id)
        if not cust:
            raise HTTPException(status_code=404, detail="未找到 xo_customer")

        sync_row = fetch_sync_by_eorder(mysql_conn, req.eorder_id)
        if not sync_row:
            raise HTTPException(status_code=404, detail="未找到 sync_key_map 记录")

        sync_grasp_id = sync_row.get("GRASP_ID")
        if sync_grasp_id:
            if constant_time_equals(sync_grasp_id, req.grasp_id):
                return {
                    "eorder_id": req.eorder_id,
                    "customer_code": cust.get("customer_code"),
                    "customer_name": cust.get("customer_name"),
                    "match_degree": "已映射",
                    "result": "GRASP_ID 已存在",
                    "action": "skip",
                    "sync_grasp_id": sync_grasp_id,
                }
            return {
                "eorder_id": req.eorder_id,
                "customer_code": cust.get("customer_code"),
                "customer_name": cust.get("customer_name"),
                "match_degree": "跳过",
                "result": "已有 GRASP_ID，未更新",
                "action": "skip",
                "sync_grasp_id": sync_grasp_id,
            }

        update_sync_map(mysql_conn, req.eorder_id, str(req.grasp_id), True, "manual")
        return {
            "eorder_id": req.eorder_id,
            "customer_code": cust.get("customer_code"),
            "customer_name": cust.get("customer_name"),
            "match_degree": "已映射",
            "result": "已写入映射",
            "action": "updated",
            "sync_grasp_id": str(req.grasp_id),
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Server error: {e}")
    finally:
        try:
            if mysql_conn:
                mysql_conn.close()
        except Exception:
            pass


@app.get("/api/auth/me")
def auth_me(request: Request):
    info = require_auth(request)
    return {
        "usercode": info["usercode"],
        "fullname": info["fullname"],
        "expires_in": max(0, int(info["exp"] - time.time())),
    }


@app.post("/api/suppliers/check")
def supplier_check(req: SupplierCheckRequest, request: Request):
    require_auth(request)
    if not req.supplier_code and req.eorder_id is None:
        raise HTTPException(status_code=400, detail="supplier_code or eorder_id required")
    if req.supplier_code and req.eorder_id is not None:
        raise HTTPException(status_code=400, detail="Do not provide both supplier_code and eorder_id")

    mysql_conn = None
    mssql_conn = None
    try:
        mysql_conn = get_mysql_conn()
        mssql_conn = get_mssql_conn()

        cust = fetch_customer_by_code(mysql_conn, code=req.supplier_code, eorder_id=req.eorder_id)
        if not cust:
            return {
                "match_degree": "未匹配",
                "result": "未找到 xo_customer",
                "candidates": [],
            }

        eorder_id = cust.get("ID")
        customer_code = cust.get("customer_code")
        customer_name = cust.get("customer_name")

        sync_row = fetch_sync_by_eorder(mysql_conn, eorder_id)
        sync_grasp_id = sync_row.get("GRASP_ID") if sync_row else None

        if sync_grasp_id:
            return {
                "eorder_id": eorder_id,
                "customer_code": customer_code,
                "customer_name": customer_name,
                "match_degree": "跳过",
                "result": "已有 GRASP_ID，未检查",
                "sync_grasp_id": sync_grasp_id,
                "candidates": [],
            }

        b = find_btype(mssql_conn, customer_code, customer_name)
        candidates = []
        if not b and customer_code:
            candidates = fetch_btypes_by_code(mssql_conn, customer_code)

        action = "mismatch"
        result_text = "未匹配"
        if b and sync_row and not sync_grasp_id:
            action = "would_update"
            result_text = "可写入 GRASP_ID"
            if not req.check_only:
                update_sync_map(mysql_conn, eorder_id, str(b.get("typeId")), True, "ok")
                action = "updated"
                result_text = "已写入映射"

        return {
            "eorder_id": eorder_id,
            "customer_code": customer_code,
            "customer_name": customer_name,
            "match_degree": "完全匹配" if b else "未匹配",
            "result": result_text,
            "action": action,
            "sync_grasp_id": sync_grasp_id,
            "btype": b,
            "candidates": candidates,
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Server error: {e}")
    finally:
        try:
            if mysql_conn:
                mysql_conn.close()
        except Exception:
            pass
        try:
            if mssql_conn:
                mssql_conn.close()
        except Exception:
            pass
