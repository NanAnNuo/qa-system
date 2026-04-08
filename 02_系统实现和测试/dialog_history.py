import json
import os
from datetime import datetime


class DialogHistory:
    def __init__(self, file_path="history.json"):
        """
        初始化对话历史管理器
        """
        self.file_path = file_path
        self.history = self.load_history()

    def load_history(self):
        """从JSON文件加载历史记录"""
        # 如果文件不存在，返回空列表
        if not os.path.exists(self.file_path):
            return []

        try:
            with open(self.file_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError) as e:
            print(f"加载历史记录失败: {e}")
            return []

    def save_history(self, question, answer):
        """
        保存单轮对话到历史记录
        """
        # 创建用户消息字典
        user_msg = {
            "role": "user",
            "content": question,
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }

        # 创建助手消息字典
        assistant_msg = {
            "role": "assistant",
            "content": answer,
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }

        # 添加到历史记录
        self.history.append(user_msg)
        self.history.append(assistant_msg)

        # 保存到文件
        try:
            with open(self.file_path, "w", encoding="utf-8") as f:
                json.dump(self.history, f, ensure_ascii=False, indent=2)
        except IOError as e:
            print(f"保存历史记录失败: {e}")

    def clear_history(self):
        """清空历史记录"""
        self.history = []
        try:
            with open(self.file_path, "w", encoding="utf-8") as f:
                json.dump(self.history, f)
        except IOError as e:
            print(f"清空历史记录失败: {e}")