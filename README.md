# 电商客服 Agent

从一段命令行对话开始，逐步搭建电商客服。这里整理了我在小哲电商 Agent 项目课中完成的练习。每课在同一份代码上继续开发，Git 标签保留各阶段的实现。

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

配置好后，运行 `python homework.py` 开始对话。

## 测试

```sh
python -m unittest discover -s tests -v
```

测试使用模拟响应，无需密钥或网络。
