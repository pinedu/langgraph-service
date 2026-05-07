# LangGraph Service Template

这是从当前 `ai_hunter` 仓库里抽出来的一套通用骨架，适合拿去开新项目。

它保留了这些架构能力：

- FastAPI 服务层
- 单接口聊天入口：普通 JSON + SSE 流式
- 文件上传与摄入子图
- LangGraph 主图 / 子图编排
- 轻量 memory + PostgreSQL checkpointer
- heavy payload 外置存储
- 控制台 + 文件日志，按天切分

## 目录

```text
langgraph_service/
  pyproject.toml
  .env.example
  .gitignore
  LICENSE
  sql/
  logs/
  tests/
  langgraph_service_template/app/
    api/
    graph/
    prompts/
    services/
    subgraphs/
    tools/
```

## 启动

```bash
cd scaffold/langgraph_service
python3 -m pip install -e '.[dev]'
cp .env.example .env
uvicorn langgraph_service_template.app.main:app --host 0.0.0.0 --port 8090 --reload
```

## 这套模板的默认流程

主图入口：

- `normalize_input`
- `hydrate_memory_context`
- 按需进入 `ingest_graph`
- `classify_intent`
- `respond`
- `finalize_answer`
- `persist_conversation_memory`

其中：

- `chat/invoke` 同时支持普通 JSON 和 SSE 流式
- `files/upload-and-ingest` 支持 `txt/csv/md` 直读，`pdf/doc/docx/xls/xlsx/xlsm` 文档 OCR，图片 OCR

## 你在新项目里通常需要改的地方

1. [langgraph_service_template/app/graph/main.py](./langgraph_service_template/app/graph/main.py)  
   把默认主图替换成你的业务节点与子图，决定主链怎么路由、怎么收口。

2. [langgraph_service_template/app/subgraphs/ingest_graph.py](./langgraph_service_template/app/subgraphs/ingest_graph.py)  
   把“材料摘要”这类通用逻辑改成你的真实入库、解析、抽取或预处理链路。

3. [langgraph_service_template/app/prompts/assistant.txt](./langgraph_service_template/app/prompts/assistant.txt)  
   改成你自己的系统提示词。

4. [langgraph_service_template/app/services/](./langgraph_service_template/app/services/)  
   添加你自己的外部 API client，比如业务后端、检索服务、数据库访问层。

5. [langgraph_service_template/app/tools/](./langgraph_service_template/app/tools/)  
   把模板自带的示例工具替换成你自己的业务工具，并在 `registry.py` 统一注册。

6. `sql/`  
   如需 PostgreSQL checkpointer / heavy payload，可直接执行里面的建表脚本。

## 新项目迁移清单

建议按这个顺序改：

1. 改包信息  
   修改 [pyproject.toml](./pyproject.toml) 里的项目名、描述、版本号。

2. 改环境配置  
   复制 [`.env.example`](./.env.example) 到 `.env`，填入你自己的模型、数据库、Redis、OCR 配置。

3. 改应用名称  
   修改 [langgraph_service_template/app/main.py](./langgraph_service_template/app/main.py) 里的 FastAPI title。

4. 改状态结构  
   修改 [langgraph_service_template/app/graph/state.py](./langgraph_service_template/app/graph/state.py)，把模板里的 `final_answer / file_summary / uploaded_files` 等字段替换成你的业务状态。

5. 改主图与子图  
   修改：
   - [langgraph_service_template/app/graph/main.py](./langgraph_service_template/app/graph/main.py)
   - [langgraph_service_template/app/subgraphs/ingest_graph.py](./langgraph_service_template/app/subgraphs/ingest_graph.py)

6. 改提示词  
   修改：
   - [langgraph_service_template/app/prompts/assistant.txt](./langgraph_service_template/app/prompts/assistant.txt)
   - [langgraph_service_template/app/prompts/router.txt](./langgraph_service_template/app/prompts/router.txt)

7. 改工具层  
   修改：
   - [langgraph_service_template/app/tools/basic_tools.py](./langgraph_service_template/app/tools/basic_tools.py)
   - [langgraph_service_template/app/tools/registry.py](./langgraph_service_template/app/tools/registry.py)

8. 改 API 出参与返回  
   修改：
   - [langgraph_service_template/app/api/routes_chat.py](./langgraph_service_template/app/api/routes_chat.py)
   - [langgraph_service_template/app/api/routes_files.py](./langgraph_service_template/app/api/routes_files.py)

9. 运行 smoke test  
   先跑：

   ```bash
   pytest -q tests/test_smoke.py
   ```

10. 再接真实业务测试  
    等 smoke test 过了，再去接真实模型、真实 OCR、真实业务后端。

## 原样复用的部分

这些文件通常可以先不动，直接沿用：

- [langgraph_service_template/app/logging_utils.py](./langgraph_service_template/app/logging_utils.py)
- [langgraph_service_template/app/middleware.py](./langgraph_service_template/app/middleware.py)
- [langgraph_service_template/app/graph/checkpointer.py](./langgraph_service_template/app/graph/checkpointer.py)
- [langgraph_service_template/app/graph/heavy_state.py](./langgraph_service_template/app/graph/heavy_state.py)
- [langgraph_service_template/app/graph/context_loader.py](./langgraph_service_template/app/graph/context_loader.py)

## 模板自检

模板自带一个最小 smoke test：

```bash
pytest -q tests/test_smoke.py
```

当前这套模板已经通过这组自检。

## 快速复制模板

如果你后面要基于这套模板连续开新项目，可以直接用：

```bash
cd scaffold/langgraph_service
./make_template_copy.sh my_new_service my_new_service
```

这会做几件事：

1. 复制当前模板目录
2. 把包目录 `langgraph_service_template/` 重命名成你指定的 Python 包名
3. 批量替换 `pyproject.toml`、README、代码里的模板包名
4. 清掉 `.DS_Store`、`__pycache__`、`.pyc`

参数说明：

- 第一个参数：新项目目录名
- 第二个参数：新项目 Python 包名

例如：

```bash
./make_template_copy.sh contract_review_service contract_review_service
```

## 和 AI Hunter 的关系

这套模板是“架构抽取版”，不是业务复制版：

- 保留了通用工程骨架
- 去掉了 AI Hunter 专属的审计节点、任务工具、裁判文书检索、案件字段
- 适合你拿去做下一个 LangGraph 服务
