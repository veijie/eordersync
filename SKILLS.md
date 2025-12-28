# EOrderSync 项目技能说明

本文档基于当前项目代码与说明文件，整理项目具备的能力（skills）。

## 范围

本项目提供两种方式维护 MySQL的客户表`XO_CUSTOMER_INFO` 与 MSSQL `btype` 的映射关系，体现在 `sync_key_map`中（需要加入TABLE_KEY='CUSTOMER_INFO'的条件）：

- 命令行脚本（`supplier.py`）执行批量同步与核查。
- Web 控制台（FastAPI + React）执行认证、检查与手动映射。

## 核心技能

### 1) 批量同步（CLI）

位置：`supplier.py`

行为：
- 扫描 `sync_key_map` 中 `TABLE_KEY='CUSTOMER_INFO'` 且 `GRASP_ID` 为空的行。
- 关联 `xo_customer` 获取 `customer_code` 与 `customer_name`。
- 查询 MSSQL `btype`，按 `userCode` + `FullName` 精确匹配。
- 匹配成功则写入 `GRASP_ID=typeId`、`sync_status=1`、`oprea_time`、`result_msg`。
- 未匹配或出错则写入 `result_msg` 并保留 `GRASP_ID` 为空。

常用参数：
- `--check`：只检查不写库。
- `--test-connections`：仅测试 MySQL/MSSQL 连接。
- `--limit N` / `-n N`：限制处理数量。
- `--supplier-code` / `-c`：按 `customer_code` 检查单个供应商。
- `--eorder-id` / `-i`：按 `xo_customer.ID` 检查单个供应商。
- `--log-file`：将日志写入文件。
- `--report-csv`：输出 CSV 报告。
- `--show-sql`：单条检查时打印 SQL 与参数。

输出：
- 控制台日志汇总成功/失败计数。
- 可选 CSV 报告（包含匹配与差异信息）。

### 2) Web API（FastAPI）

位置：`backend/app.py`

认证：
- `POST /api/auth/login`：MSSQL `loginuser` + `employee` 校验登录。
- Bearer Token 认证（`Authorization: Bearer <token>`）。
- `GET /api/auth/me`：返回当前登录信息。

健康检查：
- `GET /api/health`：返回服务状态。

供应商检查：
- `POST /api/suppliers/check`：检查单个供应商：
  - 入参：`supplier_code` 或 `eorder_id`（二选一），`check_only`。
  - 返回匹配状态、候选 `btype`、可执行动作。
  - `check_only=false` 且可写入时，执行映射更新。

待映射列表：
- `GET /api/suppliers/pending`：返回待映射的 `sync_key_map` 记录。

手动映射：
- `POST /api/suppliers/map`：为指定 `eorder_id` 写入 `GRASP_ID`。

### 3) Web 控制台（React）

位置：`frontend/`

能力：
- 使用 MSSQL 登录用户进行认证。
- 按 `supplier_code` 或 `eorder_id` 进行检查。
- 展示匹配状态与候选 `btype`。
- 选择候选并写入映射。
- 加载并选择待映射列表进行检查/映射。

## 数据来源

MySQL：
- `sync_key_map`（映射表：`TABLE_KEY`、`EORDER_ID`、`GRASP_ID`）。
- `xo_customer`（客户主数据：`ID`、`customer_code`、`customer_name`）。

MSSQL：
- `btype`（供应商表：`typeId`、`userCode`、`FullName`）。
- `loginuser`、`employee`（认证）。

## 配置

后端环境变量（见 `backend/.env.example`）：
- `APP_NAME`
- `TOKEN_TTL_SECONDS`
- `ALLOWED_ORIGINS`
- `MYSQL_HOST`、`MYSQL_PORT`、`MYSQL_USER`、`MYSQL_PASS`、`MYSQL_DB`
- `MSSQL_HOST`、`MSSQL_PORT`、`MSSQL_USER`、`MSSQL_PASS`、`MSSQL_DB`
- `LOGIN_SQL`（可选：登录 SQL 覆盖）

前端配置：
- `VITE_API_BASE`：API 基础地址。

## 常见流程

1) 批量同步：
   - `python supplier.py` 进行默认同步。
   - `--check` 预览不写库。

2) 单条检查：
   - `python supplier.py --supplier-code <code>` 或 `--eorder-id <id>`。

3) UI 手动映射：
   - 登录、检查、选择候选并写入。

## 运行提示

- 只有在找到匹配 `btype` 时才会写入 `sync_key_map`。
- CLI 的 `--check` 与 API 的 `check_only` 都会避免写库。
- 失败信息会写入 `result_msg` 便于追踪。
