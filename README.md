# 企业合规性检查规则引擎系统

基于 SWI-Prolog + Python + Go 的企业架构合规性检查规则引擎。

## 系统架构

```
┌─────────────────────────────────────────────────────────┐
│                    Go Gateway (Gin)                     │
│  ┌──────────┐  ┌───────────┐  ┌─────────────────────┐  │
│  │ 热更新   │  │ Redis缓存 │  │ Channel并发控制      │  │
│  └──────────┘  └───────────┘  └─────────────────────┘  │
└───────────────────────────┬─────────────────────────────┘
                            │ HTTP
┌───────────────────────────▼─────────────────────────────┐
│              Python Prolog Engine (Flask)               │
│  ┌───────────────────────────────────────────────────┐  │
│  │              SWI-Prolog (pyswip)                  │  │
│  │  - Datalog 规则推理                               │  │
│  │  - 递归查询支持                                   │  │
│  │  - 否定即失败 (NAF)                               │  │
│  └───────────────────────────────────────────────────┘  │
└───────────────────────────┬─────────────────────────────┘
                            │
┌───────────────────────────▼─────────────────────────────┐
│                  Fact Loader (Neo4j)                    │
│  将架构元数据转换为 Prolog Facts                         │
└─────────────────────────────────────────────────────────┘
```

## 模块说明

### 1. prolog-engine
- 核心推理引擎，基于 SWI-Prolog 和 pyswip
- 提供 HTTP API 进行规则推理
- 线程安全，支持并发查询

### 2. fact-loader
- 从 Neo4j 图数据库读取架构元数据
- 转换为 Prolog facts 格式
- 包含模拟数据生成器

### 3. rule-manager
- 规则版本管理（创建、更新、删除、激活）
- 规则语法验证
- 元数据持久化

### 4. go-gateway
- API 网关，基于 Gin 框架
- **热更新**: 自动监视规则文件变化
- **Redis 缓存**: 缓存推理结果，key = 规则版本 + 查询 hash
- **并发控制**: 使用 Channel 限制最大并发推理数

## 快速开始

### 前置要求
- Python 3.9+
- Go 1.21+
- SWI-Prolog
- Redis (可选，用于缓存)

### 安装依赖

```bash
# Python 依赖
cd prolog-engine
pip install -r requirements.txt

cd ../fact-loader
pip install -r requirements.txt

cd ../rule-manager
pip install -r requirements.txt

# Go 依赖
cd ../go-gateway
go mod download
```

### 启动服务

```bash
# 1. 启动 Prolog Engine
cd prolog-engine
python app.py

# 2. 启动 Go Gateway
cd go-gateway
go run main.go
```

### 运行测试

```bash
python test_system.py
```

## API 接口

### Go Gateway (端口 8080)

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/v1/health` | 健康检查 |
| POST | `/api/v1/query` | 执行 Prolog 查询 |
| POST | `/api/v1/facts/load` | 加载 Facts |
| POST | `/api/v1/rules/reload` | 热更新规则 |
| POST | `/api/v1/cache/clear` | 清除缓存 |
| GET | `/api/v1/compliance` | 合规性检查 |

### Prolog Engine (端口 5000)

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/health` | 健康检查 |
| POST | `/query` | 执行查询 |
| POST | `/facts/load` | 加载 Facts |
| POST | `/reload` | 重新加载规则 |

## 示例规则

规则文件位于 `rules/rules_v1.pl`，包含以下合规性检查：

1. **禁止前端直接调用数据库**
   ```prolog
   violation(front_end_calls_database(Caller, Callee)) :-
       calls(Caller, Callee, _),
       layer(Caller, "frontend"),
       layer(Callee, "database").
   ```

2. **微服务之间必须通过消息队列通信**
3. **循环依赖检测**
4. **前端只能调用 API 网关**

## 配置说明

配置文件: `config/config.yaml`

```yaml
gateway:
  port: 8080
  max_concurrent_inferences: 3    # 最大并发推理数
  cache_ttl_seconds: 300          # 缓存 TTL

redis:
  addr: "localhost:6379"
  db: 0

rules:
  directory: "./rules"
  default_version: "v1"
```

## 关键特性

### 热更新
- 自动监视 `rules/` 目录下的 `rules_*.pl` 文件
- 文件变更时自动重新加载规则
- 自动清除相关缓存

### 缓存策略
- Key: `sha256(version + ":" + query)`
- 可配置 TTL
- 规则更新时自动清除全部缓存

### 并发控制
- 使用带缓冲的 Channel 作为信号量
- 超出限制的请求排队等待
- 支持超时机制

### 大规模数据加载 (Neo4j)
- 使用分页查询（每页 1000 条）避免一次性加载导致 OOM
- 支持流式加载 Iterator，内存占用恒定
- 批量发送到 Prolog 引擎
- 命令行工具：`fact-loader/streaming_loader.py`

## Bug 修复说明

### 1. Prolog 查询内存泄漏修复
**问题**: 每次 `prolog.query()` 后未调用 `close_query()`，查询句柄累积导致内存暴涨（复杂递归查询可达 2GB）

**修复**:
- 使用 `@contextmanager` + `with` 语句确保每次查询后调用 `q.close()`
- 每 100 次查询后触发 `gc.collect()` 强制垃圾回收
- 删除查询对象后显式 `del q`

**相关代码**: [prolog_engine.py](file:///d:/标注项目/tkaitou/t5/prolog-engine/prolog_engine.py#L23-L49)

### 2. 规则热更新不生效修复
**问题**: pyswip 的 Prolog 实例是进程级的，简单的 `consult()` 无法真正清除旧规则，新请求仍走旧规则

**修复**:
- 规则文件变更时触发 **硬重启**：删除旧实例 → GC → 新建 Prolog() 实例
- 新增 `POST /restart` API 端点
- `POST /reload` 支持 `hard_restart: true` 参数
- Go 网关的文件监视器自动使用硬重启

**相关代码**:
- [prolog_engine.py - PrologProcessManager](file:///d:/标注项目/tkaitou/t5/prolog-engine/prolog_engine.py#L154-L218)
- [main.go - onRuleChange](file:///d:/标注项目/tkaitou/t5/go-gateway/main.go#L48-L57)

### 3. Neo4j 大规模数据 OOM 修复
**问题**: 10 万节点一次性加载到内存生成 facts，Python 直接 OOM

**修复**:
- Neo4j 查询使用 `SKIP / LIMIT` 分页（每页 1000 条）
- 所有加载方法返回 `Iterator[str]` 流式 yield
- 新增 `export_to_facts_file()` 导出到本地文件
- 新增 `streaming_loader.py` 命令行工具支持分批加载

**使用示例**:
```bash
# 从 Neo4j 分页导出到文件
cd fact-loader
python streaming_loader.py --source neo4j --export-only

# 从文件流式加载到引擎
python streaming_loader.py --source file --file ./facts_export.pl --batch-size 500
```

**相关代码**: [fact_loader.py](file:///d:/标注项目/tkaitou/t5/fact-loader/fact_loader.py#L48-L94)
