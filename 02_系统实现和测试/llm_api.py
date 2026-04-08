import os
from dotenv import load_dotenv
import dashscope
from dashscope import Generation

class TongyiQianwenAPI:
    def __init__(self):
        load_dotenv()
        self.api_key = os.getenv("DASHSCOPE_API_KEY")
        if not self.api_key:
            raise ValueError("请在.env文件中配置 DASHSCOPE_API_KEY...")
        dashscope.api_key = self.api_key

    def get_answer(self, prompt, history=None):
        # 构造对话历史
        messages = []
        if history:
            for user_question, assistant_answer in history:
                messages.append({"role": "user", "content": user_question})
                messages.append({"role": "assistant", "content": assistant_answer})
        messages.append({"role": "user", "content": prompt})  # 追加当前问题

        try:
            # 调用DashScope Generation接口，传入完整对话上下文
            response = Generation.call(
                model="qwen-turbo",
                messages=messages,
                parameters={
                    "temperature": 0.7,
                    "max_tokens": 1024,
                    "top_p": 0.9
                }
            )

            # 解析响应
            if response.status_code == 200:
                return response.output.text
            else:
                return f"API调用失败（状态码{response.status_code}）：{response.message}"
        except Exception as e:
            return f"调用过程出错：{str(e)}"