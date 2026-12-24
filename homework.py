"""第 01 课练习：连续对话、滑动窗口和 Token 统计。"""

from llm_client import SYSTEM, call_chat_model, extract_assistant_message, extract_token


def main() -> int:
    messages = [{"role": "system", "content": SYSTEM}]
    tokens = 0
    missing = 0
    print("输入问题开始对话，输入 quit 结束。")
    while True:
        try:
            user_message = input("顾客 > ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not user_message:
            print("请输入有效内容")
            continue
        if user_message.lower() == "quit":
            break

        turn = {"role": "user", "content": user_message}
        try:
            model_response = call_chat_model([*messages, turn])
            assistant_message = extract_assistant_message(model_response)
        except RuntimeError as exc:
            print(f"模型调用未完成：{exc}")
            return 1

        print(f"客服 > {assistant_message}")
        messages.append(turn)
        messages.append({"role": "assistant", "content": assistant_message})
        # 保留角色说明和最近三轮问答，每轮各有一条用户消息和客服回复。
        if len(messages) > 7:
            messages = messages[:1] + messages[-6:]

        token = extract_token(model_response)
        if token is None:
            missing += 1
        else:
            tokens += token

    print(f"本次对话已报告的 Token 用量为 {tokens}")
    if missing:
        print(f"另有 {missing} 轮未报告用量。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
