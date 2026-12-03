# 版据 · 家电服务简报版本索引

售后坐席输入机型、序列号与关键词，从当前发布的服务简报中找到适用条目。编辑可以在暂未上线的快照中试搜并核对覆盖范围。

澄栖家电的 18 人售后班组从产品组接收虚构的 PDF 和文本简报。坐席过去在共享盘按文件名查找，再打开原稿核对三件事：是否还有较新的更正、是否适用于报修机型、是否覆盖来电设备的序列号。版本库接收编辑录入的简报正文和原稿文件名，发布审核人审定覆盖后切换快照，坐席和工单系统通过查询接口消费已生效内容。示例涉及包装标识和套件代码。

## 启动

```sh
cp .env.example .env
docker compose up -d --build --wait
docker compose exec -T backend python -m scripts.seed_demo
curl http://127.0.0.1:18391/health
```

| 接入点 | 地址 | 职责 |
|---|---|---|
| Nginx 网关 | `127.0.0.1:18391` | 统一代理和健康检查 |
| FastAPI | `127.0.0.1:19391` | Python 3.11.2 API 和 OpenAPI JSON |
| PostgreSQL 16 | `127.0.0.1:17891` | 设备、简报、快照、倒排和任务记录 |
| Redis 7 | Compose 私网 | Worker 心跳 |
| Python worker | Compose 私网 | 执行快照索引构建 |

启用 `SEED_DEMO=true` 时，应用启动自动填充演示数据。连接变量为 `DATABASE_URL`、`REDIS_URL` 和 `PROJECT_ID`。本地可以切换 `GATEWAY_PORT`、`BACKEND_PORT` 和 `DB_PORT`，正式部署时应替换示例 `JWT_SECRET` 和数据库口令，并关闭演示账号填充。源码位于 `backend/domain`，数据库结构位于 `backend/migrations`，公共运行时位于 `backend/core`。在宿主机开发时，安装 `backend/requirements.txt` 后可从 `backend` 目录运行 `uvicorn main:app --reload`，并将数据库、Redis 配置为宿主可达地址。许可证见 `LICENSE`。

| 账号 | 演示密码 | 操作 |
|---|---|---|
| viewer | `viewer-wangxu-demo` | 查看机型与简报目录、发布历史和在线检索 |
| operator | `operator-wangxu-demo` | 追踪修订、登记更正、选定快照、查覆盖缺口和试搜 |
| operator2 | `operator2-wangxu-demo` | 与 operator 平行的第二坐席，用于双人标注评测用例 |
| admin | `admin-wangxu-demo` | 审批发布、登记新型号或简报系列、裁定标注分歧，也可执行编辑操作 |

使用 `POST /auth/login`，JSON 正文为 `{"username":"viewer","password":"viewer-wangxu-demo"}`，后续请求携带返回的 `access_token` 作为 Bearer JWT。登录后，可从 `GET /openapi.json` 查看 API 参数和类型。

## 一天的工作剧本

1. 07:35，从 `GET /bulletins/models` 查出轻栖台面清洁机 QX-17 的登记序列号为 1000–2999。用 `GET /bulletins/search?model=QX-17&serial=2800&q=KIT12` 查到旧文件 `QX-KIT-r1.pdf`。
2. 07:40，编辑登记 QX-KIT，更正稿 `QX-KIT-r2.pdf` 将套件编号调整为 KIT27，录入的序列区间为 1000–2500。
3. 07:45，编辑连同 QX-BOX 与 JF-LABEL 的旧修订提交候选快照，用 `GET /jobs/{id}` 查看倒排构建结果，用候选预览对比序列号 2400 和 2800 的结果。
4. 08:05，审核人读取 `GET /bulletins/snapshots/{id}/review`，看到必配简报缺口 2501–2999。调用发布接口得到 409，坐席继续看到 KIT12。
5. 09:15，编辑登记补齐 1000–2999 的 `QX-KIT-r3.pdf`，提交新快照。QX-BOX 的可选局部覆盖保留，原候选稿不需要修改。
6. 09:30，管理员清点候选版本、指纹和空的覆盖缺口列表，调用 `POST /bulletins/snapshots/{id}/publish`。
7. 09:45，坐席查询序列号 2800 的 KIT27 得到 r3。编辑从已退役快照试搜 KIT12，仍能复核更正前结果。

## 构建和检索口径

标题与正文先做 NFKC 归一并折叠大小写，汉字取一元和相邻二元词项，英文和料号取连续字母数字。Worker 将每个快照的文档长度与词频写入 PostgreSQL。BM25 在同机型快照文档上计算 (k_1=1.2, b=0.75)，使用 `log(1 + (N - df + 0.5) / (df + 0.5))` 作为逆文档频率。序列号适用性作为硬条件，同分按简报代码排序。快照内容经同步去序后生成 SHA-256，修订组合一致时指纹可复验。无可分词文本或序列号越界会返回 422。

索引状态 `queued / built / active / retired` 定义在 `020_index_snapshots.sql` 和 `domain/contracts.py`，构建、发布及读权限分别由 `indexing.py`、`publishing.py` 和 `snapshots.py` 使用。账号角色 `admin / operator / viewer` 定义在 `001_core.sql`，授权集中在 `core/access.py`，各 API 声明允许的角色。快照带 `base_snapshot_id`，现用快照已变化时要以现用版本为基线重新提交。新登记的必配系列从下一次发布覆盖审查开始纳入。

## 索引评测

`GET/POST /evaluations/cases` 维护带机型、序列号和问法的评测用例。两名坐席（`operator` 与 `operator2`）各自调用 `POST /evaluations/cases/{id}/annotations` 提交标注；标注全部保留在 `evaluation_annotations`，同一坐席对同一用例可重复提交以更正。第二条标注与第一条一致时用例自动定案，`decision_source=agreement`；不一致则置为 `escalated`，由 `admin` 调用 `POST /evaluations/cases/{id}/adjudication` 裁定，`decision_source=adjudication`。标注先落库后结算，主管裁定前后两条标注都保留。

`POST /evaluations/runs` 选定两个已构建快照（基准与候选），入队 `evaluate_bulletin_index`。Worker 在“接单”时冻结用例集合：只纳入接单时刻已定案的用例，接单后才定案的用例留给下一次运行。逐例计算正确简报在两份快照中的名次并各自提交，因此中断后续跑只补没算完的用例，已完成用例不重复计。基准在前三、候选跌出前三（含未命中）记为退步，结果按简报系列写入 `evaluation_regressions`，返回 `baseline_rank / candidate_rank` 及“第 N 名 / 未命中”文字。`POST /evaluations/runs/{id}/retry` 可重排退步或中断的运行；已完成的用例保留，只重跑 pending 的。`GET /evaluations/runs/{id}` 给出用例逐条名次和退步清单。

Worker 以 `running` 状态执行任务：启动时把崩溃遗留的 `running` 作业重新排回 `queued`，评测逐例提交，续跑不会重复记为退步；任务失败时对应 `evaluation_runs` 置为 `failed`。
