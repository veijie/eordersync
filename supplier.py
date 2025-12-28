#!/usr/bin/env python3
import os
import sys
import logging
from datetime import datetime
import argparse

from dotenv import load_dotenv

load_dotenv()

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
logging.basicConfig(
    level=getattr(logging, LOG_LEVEL.upper(), logging.INFO),
    format="%(asctime)s [%(levelname)s] %(message)s"
)

import pymysql
import pymssql
import csv
import json

MAX_RESULT_MSG_LEN = 255


def truncate_msg(msg, max_len=MAX_RESULT_MSG_LEN):
    if msg is None:
        return None
    text = str(msg)
    if len(text) <= max_len:
        return text
    return text[:max_len - 3] + "..."


def format_summary_lines(title, lines):
    header = f'[{title}]'
    body = "\n".join(f'- {line}' for line in lines if line)
    return f'{header}\n{body}'


def escape_csv_formula(value):
    if value is None:
        return ""
    text = str(value)
    if text and text[0] in ("=", "+", "-", "@"):
        return "'" + text
    return text


def validate_args(args, parser):
    if args.limit is not None and args.limit < 0:
        parser.error("--limit 不能为负数")
    if args.supplier_code is not None and not args.supplier_code.strip():
        parser.error("--supplier-code 不能为空")
    if args.supplier_code and args.eorder_id is not None:
        parser.error("--supplier-code 和 --eorder-id 不能同时使用")


def get_mysql_conn():
    return pymysql.connect(host=os.getenv('MYSQL_HOST'),
                           port=int(os.getenv('MYSQL_PORT', 3306)),
                           user=os.getenv('MYSQL_USER'),
                           password=os.getenv('MYSQL_PASS'),
                           db=os.getenv('MYSQL_DB'),
                           charset='utf8mb4',
                           cursorclass=pymysql.cursors.DictCursor,
                           autocommit=False)


def get_mssql_conn():
    return pymssql.connect(server=os.getenv('MSSQL_HOST'),
                           port=int(os.getenv('MSSQL_PORT', 1433)),
                           user=os.getenv('MSSQL_USER'),
                           password=os.getenv('MSSQL_PASS'),
                           database=os.getenv('MSSQL_DB'))


def fetch_pending(mysql_conn, only_unique_unmapped=False):
    sql = """
    SELECT sk.EORDER_ID, xc.customer_code, xc.customer_name
    FROM sync_key_map sk
    LEFT JOIN xo_customer xc ON sk.EORDER_ID = xc.ID
    WHERE sk.TABLE_KEY = 'CUSTOMER_INFO' AND (sk.GRASP_ID IS NULL OR sk.GRASP_ID = '')
    """
    if only_unique_unmapped:
        # ensure there is no other mapped row for the same EORDER_ID and that the pair is unique
        sql += """
        AND NOT EXISTS (
            SELECT 1 FROM sync_key_map sk2
            WHERE sk2.TABLE_KEY='CUSTOMER_INFO' AND sk2.EORDER_ID=sk.EORDER_ID AND sk2.GRASP_ID IS NOT NULL
        )
        AND (SELECT COUNT(1) FROM sync_key_map sk3 WHERE sk3.TABLE_KEY='CUSTOMER_INFO' AND sk3.EORDER_ID=sk.EORDER_ID) = 1
        """
    with mysql_conn.cursor() as cur:
        cur.execute(sql)
        return cur.fetchall()


def fetch_customer_by_code(mysql_conn, code=None, eorder_id=None, show_sql=False):
    if eorder_id is not None:
        sql = "SELECT ID, customer_code, customer_name FROM xo_customer WHERE ID=%s"
        params = (eorder_id,)
    else:
        sql = "SELECT ID, customer_code, customer_name FROM xo_customer WHERE customer_code=%s"
        params = (code,)
    if show_sql:
        print('SQL:', sql, 'PARAMS:', params)
    with mysql_conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchone()


def fetch_sync_by_eorder(mysql_conn, eorder_id, show_sql=False):
    sql = "SELECT * FROM sync_key_map WHERE TABLE_KEY='CUSTOMER_INFO' AND EORDER_ID=%s"
    params = (eorder_id,)
    if show_sql:
        print('SQL:', sql, 'PARAMS:', params)
    with mysql_conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchone()


def find_btype(mssql_conn, usercode, fullname):
    sql = "SELECT typeId, userCode, FullName FROM btype WHERE userCode=%s AND FullName=%s"
    params = (usercode, fullname)
    # note: show_sql printing handled by caller if needed
    with mssql_conn.cursor(as_dict=True) as cur:
        cur.execute(sql, params)
        row = cur.fetchone()
        return row


def fetch_btype_by_id(mssql_conn, type_id):
    sql = "SELECT typeId, userCode, FullName FROM btype WHERE typeId=%s"
    params = (type_id,)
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
    now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    sync_status = 1 if success else 0
    sql = """
    UPDATE sync_key_map
    SET GRASP_ID=%s, sync_status=%s, oprea_time=%s, result_msg=%s
    WHERE TABLE_KEY='CUSTOMER_INFO' AND EORDER_ID=%s
    """
    msg = truncate_msg(msg)
    with mysql_conn.cursor() as cur:
        cur.execute(sql, (grasp_id, sync_status, now, msg, eorder_id))
    mysql_conn.commit()


def mark_result(mysql_conn, eorder_id, success, msg):
    now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    sync_status = 1 if success else 0
    sql = """
    UPDATE sync_key_map
    SET sync_status=%s, oprea_time=%s, result_msg=%s
    WHERE TABLE_KEY='CUSTOMER_INFO' AND EORDER_ID=%s
    """
    msg = truncate_msg(msg)
    with mysql_conn.cursor() as cur:
        cur.execute(sql, (sync_status, now, msg, eorder_id))
    mysql_conn.commit()


def main(limit=None, check_only=False, test_connections=False):
    mysql_conn = None
    mssql_conn = None
    try:
        if test_connections:
            # only test DB connections
            try:
                mysql_conn = get_mysql_conn()
                logging.info('MySQL 连接成功')
            except Exception as e:
                logging.exception('MySQL 连接失败: %s', e)
                return 2
            try:
                mssql_conn = get_mssql_conn()
                logging.info('MSSQL 连接成功')
            except Exception as e:
                logging.exception('MSSQL 连接失败: %s', e)
                return 2
            return 0

        mysql_conn = get_mysql_conn()
        mssql_conn = get_mssql_conn()

        pending = fetch_pending(mysql_conn, only_unique_unmapped=check_only)
        if limit is not None and limit > 0:
            pending = pending[:int(limit)]
        logging.info('待处理行数: %d', len(pending))

        success_count = 0
        fail_count = 0
        success_lines = []
        fail_lines = []

        for row in pending:
            eorder_id = row.get('EORDER_ID')
            code = row.get('customer_code')
            name = row.get('customer_name')
            if not code and not name:
                msg = 'customer_code 和 customer_name 均为空'
                logging.warning('EORDER_ID %s: %s', eorder_id, msg)
                if check_only:
                    fail_lines.append(f'{eorder_id} | - | - | {msg}')
                if not check_only:
                    mark_result(mysql_conn, eorder_id, False, msg)
                fail_count += 1
                continue

            try:
                b = find_btype(mssql_conn, code, name)
            except Exception as e:
                msg = f'MSSQL 查询错误: {e}'
                logging.exception('EORDER_ID %s: %s', eorder_id, msg)
                if check_only:
                    fail_lines.append(f'{eorder_id} | {code} | {name} | MSSQL 查询错误')
                if not check_only:
                    mark_result(mysql_conn, eorder_id, False, msg)
                fail_count += 1
                continue

            if not b:
                msg = '未找到匹配的 btype'
                candidate_count = 0
                try:
                    if code:
                        candidates = fetch_btypes_by_code(mssql_conn, code)
                        candidate_count = len(candidates)
                        if check_only:
                            fail_lines.append(f'{eorder_id} | {code} | {name} | 候选 {candidate_count}')
                    else:
                        if check_only:
                            fail_lines.append(f'{eorder_id} | - | {name} | 候选 0')
                except Exception as e:
                    logging.exception('MSSQL 查询 btype(userCode) 错误: %s', e)
                logging.info('EORDER_ID %s: 未匹配, 候选 %d (%s,%s)', eorder_id, candidate_count, code, name)
                if not check_only:
                    mark_result(mysql_conn, eorder_id, False, msg)
                fail_count += 1
                continue

            grasp_id = str(b.get('typeId'))
            if check_only:
                logging.info('EORDER_ID %s: 匹配, GRASP_ID %s', eorder_id, grasp_id)
                success_lines.append(f'{eorder_id} | {code} | {name} | GRASP_ID {grasp_id}')
                success_count += 1
                continue

            try:
                update_sync_map(mysql_conn, eorder_id, grasp_id, True, 'ok')
                logging.info('EORDER_ID %s 已映射到 GRASP_ID %s', eorder_id, grasp_id)
                success_count += 1
            except Exception as e:
                msg = f'MySQL 更新错误: {e}'
                logging.exception('EORDER_ID %s: %s', eorder_id, msg)
                mark_result(mysql_conn, eorder_id, False, msg)
                fail_count += 1

        logging.info('汇总: 成功 %d, 失败 %d', success_count, fail_count)
        if check_only:
            if success_lines:
                logging.info('--- 匹配成功 ---')
                for line in success_lines:
                    logging.info(line)
            if fail_lines:
                logging.info('--- 未匹配 ---')
                for line in fail_lines:
                    logging.info(line)
        return 0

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


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Sync xo_customer -> btype mapping into sync_key_map')
    parser.add_argument('--limit', '-n', help='limit number of rows to process', type=int)
    parser.add_argument('--check', action='store_true', help='only check mappings, do not write to DB')
    parser.add_argument('--test-connections', action='store_true', help='only test DB connections and exit')
    parser.add_argument('--supplier-code', '-c', help='check a specific supplier by customer_code (no write unless --check not set)')
    parser.add_argument('--eorder-id', '-i', help='check a specific supplier by xo_customer.ID (no write unless --check not set)', type=int)
    parser.add_argument('--log-file', help='write logs to file')
    parser.add_argument('--report-csv', help='path to write CSV report')
    parser.add_argument('--show-sql', action='store_true', help='print SQL used during single-supplier check')

    args = parser.parse_args()
    validate_args(args, parser)

    # If no args provided, show help (usage) for user and run default behavior for compatibility
    if len(sys.argv) == 1:
        print('\n未提供参数 — 为兼容性执行默认同步。\n')
        print('可用参数与用法:')
        parser.print_help()
        print('\n开始执行默认同步...')

    # configure file logging if requested
    if args.log_file:
        fh = logging.FileHandler(args.log_file)
        fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logging.getLogger().addHandler(fh)

    if args.supplier_code or args.eorder_id:
        mysql_conn = None
        mssql_conn = None
        try:
            mysql_conn = get_mysql_conn()
            mssql_conn = get_mssql_conn()
        except Exception as e:
            logging.exception('数据库连接失败: %s', e)
            sys.exit(2)

        supplier_code = args.supplier_code.strip() if args.supplier_code is not None else None
        cust = fetch_customer_by_code(mysql_conn, code=supplier_code, eorder_id=args.eorder_id, show_sql=args.show_sql)
        if not cust:
            logging.error('未找到 xo_customer: %s', supplier_code or args.eorder_id)
            print(format_summary_lines('查询结果', [
                '匹配程度: 未匹配',
                f'结果: 未找到 xo_customer ({supplier_code or args.eorder_id})',
            ]))
            try:
                mysql_conn.close()
            except Exception:
                pass
            try:
                mssql_conn.close()
            except Exception:
                pass
            sys.exit(1)

        eorder_id = cust.get('ID')
        customer_code = cust.get('customer_code')
        customer_name = cust.get('customer_name')

        sync_row = fetch_sync_by_eorder(mysql_conn, eorder_id, show_sql=args.show_sql)
        if not sync_row:
            logging.warning('未找到 sync_key_map, EORDER_ID %s', eorder_id)

        try:
            if args.show_sql:
                print('SQL: SELECT typeId, userCode, FullName FROM btype WHERE userCode=%s AND FullName=%s', 'PARAMS:', (customer_code, customer_name))
            b = find_btype(mssql_conn, customer_code, customer_name)
        except Exception as e:
            logging.exception('MSSQL 查询错误: %s', e)
            print('MSSQL 查询错误:', e)
            try:
                mysql_conn.close()
            except Exception:
                pass
            try:
                mssql_conn.close()
            except Exception:
                pass
            sys.exit(2)

        if not b:
            logging.info('未找到 btype, userCode=%s fullname=%s', customer_code, customer_name)

        sync_grasp_id = None
        if sync_row:
            sync_grasp_id = sync_row.get('GRASP_ID')

        b_by_id = None
        if sync_grasp_id:
            try:
                b_by_id = fetch_btype_by_id(mssql_conn, sync_grasp_id)
            except Exception as e:
                logging.exception('MSSQL 查询 btype(typeId) 错误: %s', e)
                b_by_id = None

        # If check flag not set and mapping exists, perform update
        # prepare CSV row for report if requested
        csv_rows = []
        row_out = {
            'EORDER_ID': eorder_id,
            'customer_code': customer_code,
            'customer_name': customer_name,
            'sync_exists': bool(sync_row),
            'sync_row': json.dumps(sync_row, default=str, ensure_ascii=False),
            'btype_exists': bool(b),
            'btype': json.dumps(b, default=str, ensure_ascii=False),
            'action': None,
            'result_msg': None,
        }

        match_ok = True
        mismatch_reasons = []
        need_check = (not sync_row) or (not sync_grasp_id)
        if not sync_row:
            match_ok = False
            mismatch_reasons.append('sync_key_map 缺失')
        elif not sync_grasp_id:
            match_ok = False
            mismatch_reasons.append('GRASP_ID 为空')

        if need_check:
            if sync_grasp_id:
                if not b_by_id:
                    match_ok = False
                    mismatch_reasons.append(f'btype(typeId={sync_grasp_id}) 不存在')
                else:
                    if b_by_id.get('userCode') != customer_code or b_by_id.get('FullName') != customer_name:
                        match_ok = False
                        mismatch_reasons.append('btype 与 xo_customer 代码/名称不一致')

            if not b:
                match_ok = False
                mismatch_reasons.append('未找到 btype(按 code/name)')
            elif sync_grasp_id and str(b.get('typeId')) != str(sync_grasp_id):
                match_ok = False
                mismatch_reasons.append('GRASP_ID 与 code/name 对应的 btype 不一致')

        update_possible = bool(sync_row and not sync_grasp_id and b)

        if args.check:
            logging.info('仅检查模式: 不写入数据库')
            if sync_grasp_id:
                row_out['action'] = 'skip'
                row_out['result_msg'] = '已有 GRASP_ID，跳过检查'
            elif update_possible:
                row_out['action'] = 'would_update'
                row_out['result_msg'] = '可写入 GRASP_ID'
            else:
                row_out['action'] = 'mismatch'
                row_out['result_msg'] = '; '.join(mismatch_reasons) if mismatch_reasons else '不匹配'
        else:
            if update_possible:
                try:
                    update_sync_map(mysql_conn, eorder_id, str(b.get('typeId')), True, 'ok')
                    logging.info('已更新 sync_key_map, EORDER_ID %s', eorder_id)
                    row_out['action'] = 'updated'
                    row_out['result_msg'] = 'ok'
                except Exception as e:
                    logging.exception('更新 sync_key_map 失败: %s', e)
                    row_out['action'] = 'update_failed'
                    row_out['result_msg'] = str(e)
            else:
                row_out['action'] = 'nothing'
                row_out['result_msg'] = '; '.join(mismatch_reasons) if mismatch_reasons else '未满足更新条件'

        csv_rows.append(row_out)

        match_degree = '完全匹配' if match_ok else '未匹配'
        result_text = '匹配成功' if match_ok else '匹配失败'
        if row_out['action'] == 'updated':
            result_text = '已写入映射'
        elif row_out['action'] == 'skip':
            result_text = '已有 GRASP_ID，未检查'
        elif row_out['action'] == 'would_update':
            result_text = '可写入（检查模式）'
        elif row_out['action'] in ('mismatch', 'nothing'):
            result_text = row_out['result_msg']
        elif row_out['action'] == 'update_failed':
            result_text = f'写入失败: {row_out["result_msg"]}'

        extra_lines = []
        if not match_ok and customer_code:
            try:
                alt_btypes = fetch_btypes_by_code(mssql_conn, customer_code)
            except Exception as e:
                alt_btypes = []
                logging.exception('MSSQL 查询 btype(userCode) 错误: %s', e)
            if alt_btypes:
                extra_lines.append('btype(userCode) 候选:')
                for item in alt_btypes:
                    extra_lines.append(f'- {item.get("typeId")} | {item.get("userCode")} | {item.get("FullName")}')
            else:
                extra_lines.append('btype(userCode) 候选: 无')

        print(format_summary_lines('查询结果', [
            f'EORDER_ID: {eorder_id}',
            f'supplier_code: {customer_code}',
            f'customer_name: {customer_name}',
            f'匹配程度: {match_degree}',
            f'结果: {result_text}',
        ] + extra_lines))

        # write CSV if requested
        if args.report_csv:
            try:
                with open(args.report_csv, 'w', newline='', encoding='utf-8') as f:
                    writer = csv.DictWriter(f, fieldnames=list(csv_rows[0].keys()))
                    writer.writeheader()
                    for r in csv_rows:
                        safe_row = {k: escape_csv_formula(v) for k, v in r.items()}
                        safe_row['result_msg'] = truncate_msg(safe_row.get('result_msg'))
                        writer.writerow(safe_row)
                logging.info('已写入 CSV 报告: %s', args.report_csv)
            except Exception:
                logging.exception('写入 CSV 报告失败')

        try:
            mysql_conn.close()
        except Exception:
            pass
        try:
            mssql_conn.close()
        except Exception:
            pass
        sys.exit(0)

    rc = main(limit=args.limit, check_only=args.check, test_connections=args.test_connections)
    sys.exit(rc)
