# 电商客服 Agent

从一段命令行对话开始，逐步搭建电商客服。这里整理了我在小哲电商 Agent 项目课中完成的练习。每课在同一份代码上继续开发，Git 标签保留各阶段的实现。

| 版本 | 练习 | 入口 |
| --- | --- | --- |
| [lesson-01](https://github.com/chidingxuan/E-commerce-customer-service-agent/tree/lesson-01) | 终端连续对话、三轮历史和 Token 汇总 | [homework.py](homework.py) |
| [lesson-02](https://github.com/chidingxuan/E-commerce-customer-service-agent/tree/lesson-02) | FastAPI 对话接口、会话隔离和错误处理 | [backend/main.py](https://github.com/chidingxuan/E-commerce-customer-service-agent/blob/lesson-02/backend/main.py) |
| [lesson-03](https://github.com/chidingxuan/E-commerce-customer-service-agent/tree/lesson-03) | 客服角色、回答来源和业务能力边界 | [customer_service_agent.py](backend/agents/customer_service_agent.py) |

比较相邻版本　[01 → 02](https://github.com/chidingxuan/E-commerce-customer-service-agent/compare/lesson-01...lesson-02) · [02 → 03](https://github.com/chidingxuan/E-commerce-customer-service-agent/compare/lesson-02...lesson-03)

## 第 03 课 · 客服能确认优惠吗？

顾客说“我是会员，这张券能和满减一起用吗？”。客服可以告诉顾客去哪里核对，但没有读过这张券的使用规则。即使模型给出肯定答复，也不能据此认定优惠可以叠加。

按[本地运行](#本地运行)说明启动服务，在 [API 文档](http://127.0.0.1:8000/docs) 中展开 `POST /chat`，点击 **Try it out**，填入下面的请求并点击 **Execute**。

```json
{
  "session_id": "coupon-demo",
  "runtime_user_id": "customer-1",
  "runtime_member_level": "gold",
  "user_message": "我是会员，这张券能和满减一起用吗？"
}
```

读响应时，先看 `session_state.llm_customer_boundary`，再看 `answer`。

| 字段 | 这次请求能确认什么 |
| --- | --- |
| `answer_source` | `llm_only` 表示回复由聊天模型生成。 |
| `promotion_rules`、`order_logistics`、`refund_policy` | 三项均为 `not_connected`，没有查询促销、物流或退款数据。 |
| `business_tools` | `not_connected`，没有办理退款等业务。 |

顶层的 `reasoning_summary` 由后端生成，记录本次用了几轮历史、是否查询了业务数据。请求里设 `"reasoning_view": "off"` 或 `"debug": false` 可隐藏摘要，回答来源仍会返回。

[消息组装函数](backend/agents/customer_service_agent.py) 只发送客服说明、最近三轮成功问答和本次问题。顾客自己说的“我是会员”会随问题发给模型，独立传入的 `runtime_member_level` 只保留在响应的 `session_state.runtime_context` 中。这个示例没有核验会员身份。

## 第 02 课 · 让不同会话各自保留三轮问答

在同一会话里先说“我想买耳机”，再问“它适合跑步吗？”，模型会收到第一轮问答。换一个会话发送相同的追问，模型就看不到之前提过的耳机。可以用下面的请求在本地验证。

```json
{
  "session_id": "demo-1",
  "runtime_user_id": "customer-1",
  "user_message": "我想买耳机"
}
```

第二次只改 `user_message`，观察 `answer` 和 `session_state.message_count`。连续两次成功后计数应为 2。将 `session_id` 换成新的值再提问，计数从 1 开始。也可用 `GET /health` 检查服务，用 `GET /capabilities` 查看支持的功能。

### 一条请求经过哪些文件

1. [schemas.py](backend/api/schemas.py) 定义请求和响应字段。[routes.py](backend/api/routes.py) 接收通过校验的请求，模型调用失败时返回 HTTP 503。
2. [customer_service_agent.py](backend/agents/customer_service_agent.py) 按用户 ID 和会话 ID 查找历史，取最近三轮问答，加上本次提问。只有收到有效回复，才更新历史和计数。
3. [llm_client.py](llm_client.py) 负责发送模型请求。昵称、会员等级和页面信息随响应返回，未拼进模型消息。

这个版本仅供本机单进程练习。会话保存在进程内存里，重启后清空，暂无会话过期机制。调用方传入的用户 ID 未经身份验证。请勿直接对公网开放。尚未接入订单或优惠数据，模型回复无法确认真实业务结果。

## 第 01 课 · 终端里的多轮对话

运行 [homework.py](homework.py)，试着先问“我想给爸爸买一副降噪耳机”，接着问“如果他戴眼镜呢？”。第二次请求会带上前一轮问答。输入 `quit` 退出，程序会汇总模型报告的 Token 用量，并单独提示有多少轮缺少统计。

- [homework.py](homework.py) 保留系统消息和最近三轮完整问答。第五次提问时，模型能看到第 2 到第 4 轮的对话和本次问题。
- [llm_client.py](llm_client.py) 调用兼容 OpenAI Chat Completions 的服务，解析回复和 `usage.total_tokens`。

## 本地运行

使用 Python 3.12 或更高版本。在仓库根目录创建并激活虚拟环境。

| 系统 | 创建 | 激活 |
| --- | --- | --- |
| Windows PowerShell | `py -m venv .venv` | `.\.venv\Scripts\Activate.ps1` |
| macOS / Linux | `python3 -m venv .venv` | `source .venv/bin/activate` |

```sh
python -m pip install -r requirements.txt
```

首次运行脚本前，将 [.env.example](.env.example) 复制为 `.env`，填写自己的 `AGENT_OPENAI_API_KEY`，并确认接口地址和模型名与服务商一致。也可以直接设置这三个环境变量。请勿提交密钥。对话会发给配置的模型服务，可能产生费用，请用虚构的顾客信息练习。

第 01 课运行 `python homework.py`。第 02、03 课在仓库根目录启动服务。

```sh
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

打开 [API 文档](http://127.0.0.1:8000/docs) 发送请求，或查看 [服务状态](http://127.0.0.1:8000/health) 和 [当前能力](http://127.0.0.1:8000/capabilities)。

## 测试

```sh
python -m unittest discover -s tests -v
```

测试使用模拟响应，无需密钥或网络。
