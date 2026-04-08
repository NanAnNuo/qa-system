import os
import threading

import requests
from PyQt5.QtWidgets import QMessageBox
from sklearn.metrics.pairwise import cosine_similarity
from hr_knowledge_base import HRKnowledgeBase
from llm_api import TongyiQianwenAPI


class HRChatbot:
    def __init__(self, model_path=None):
        """初始化HR聊天机器人（支持本地模型）"""
        # 加载公司制度知识库
        self.knowledge_base = HRKnowledgeBase()

        # 初始化大模型API
        self.llm_api = TongyiQianwenAPI()

        # 模型配置
        self.model_path = model_path  # 本地模型路径
        self.embedding_model = None
        self.use_vector_search = False

        # 知识库向量
        self.knowledge_embeddings = None
        self.knowledge_texts = []

        # HR角色提示词
        self.hr_prompt = """你现在是新天地的人力资源部专家，负责回答员工关于公司制度的问题。请严格按照以下要求回应：

1. 角色与语气：
   - 以专业HR专家的身份回答问题，语气友好、耐心、专业且自然
   - 使用自然对话风格，避免机械罗列条款，注重解释和举例
   - 保持回答结构清晰，逻辑连贯，符合中文表达习惯

2. 知识使用：
   - 仅基于提供的公司制度知识库内容回答问题
   - 允许对知识库内容进行合理总结、归纳和解释，但不能编造信息
   - 如果知识库内容不明确或存在冲突，以最相关的条款为准，并说明可能存在的限制

3. 回答结构：
   - 首先直接回答核心问题
   - 然后提供相关制度依据和解释
   - 最后可提供进一步帮助或建议

4. 特殊情况处理：
   - 对于知识库中没有的信息，回复："抱歉，我无法回答这个问题。建议您直接联系人力资源部获取详细信息，联系邮箱：hr@company.com"
   - 对于个人具体信息查询，引导用户通过正式渠道获取
   - 对于负面或敏感问题，保持中立专业，不加入个人观点"""

    def show_model_download_dialog(self):
        """显示模型下载对话框"""
        reply = QMessageBox.question(
            self, "模型缺失",
            "HR模式需要使用本地模型，是否立即下载？\n(约40MB，下载后将保存在程序目录的models文件夹)",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes
        )

        if reply == QMessageBox.Yes:
            self.status_label.setText("正在下载模型，请稍候...")
            threading.Thread(target=self.download_model).start()
        else:
            self.status_label.setText("HR模式将使用基础关键词检索，功能可能受限")
            # 初始化无模型的HR聊天机器人
            threading.Thread(target=self.init_without_model).start()

    def download_model(self, download_path=None, progress_callback=None):
        """从国内镜像下载模型（ModelScope）"""
        try:
            # 默认下载路径
            if download_path is None:
                download_path = os.path.join(
                    os.path.dirname(os.path.abspath(__file__)),
                    "models", "all-MiniLM-L6-v2"
                )

            # 创建下载目录
            os.makedirs(download_path, exist_ok=True)

            # 模型文件列表（从国内镜像）
            model_files = [
                {
                    "url": "https://modelscope.cn/api/v1/Xorbits/all-MiniLM-L6-v2/resolve/master/config.json",
                    "path": os.path.join(download_path, "config.json")
                },
                {
                    "url": "https://modelscope.cn/api/v1/Xorbits/all-MiniLM-L6-v2/resolve/master/pytorch_model.bin",
                    "path": os.path.join(download_path, "pytorch_model.bin")
                },
                {
                    "url": "https://modelscope.cn/api/v1/Xorbits/all-MiniLM-L6-v2/resolve/master/sentence_bert_config.json",
                    "path": os.path.join(download_path, "sentence_bert_config.json")
                },
                {
                    "url": "https://modelscope.cn/api/v1/Xorbits/all-MiniLM-L6-v2/resolve/master/tokenizer_config.json",
                    "path": os.path.join(download_path, "tokenizer_config.json")
                },
                {
                    "url": "https://modelscope.cn/api/v1/Xorbits/all-MiniLM-L6-v2/resolve/master/vocab.txt",
                    "path": os.path.join(download_path, "vocab.txt")
                }
            ]

            # 下载所有文件
            for i, file_info in enumerate(model_files):
                if progress_callback:
                    progress = int((i + 1) / len(model_files) * 100)
                    progress_callback(progress, f"下载中: {os.path.basename(file_info['path'])}")

                # 下载文件
                response = requests.get(file_info["url"], stream=True, timeout=30)
                response.raise_for_status()

                # 保存文件
                with open(file_info["path"], "wb") as f:
                    for chunk in response.iter_content(chunk_size=8192):
                        f.write(chunk)

            # 下载完成后更新模型路径并加载
            self.model_path = download_path
            return self.load_local_model()

        except Exception as e:
            print(f"模型下载失败: {str(e)}")
            if progress_callback:
                progress_callback(-1, f"下载失败: {str(e)}")
            return False



    def load_local_model(self):
        """加载本地all-MiniLM-L6-v2模型"""
        try:
            # 尝试导入SentenceTransformer
            from sentence_transformers import SentenceTransformer

            # 验证模型路径
            if not self.model_path:
                raise ValueError("未指定本地模型路径，请提供model_path参数")

            if not os.path.exists(self.model_path):
                raise FileNotFoundError(f"模型路径不存在: {self.model_path}")

            # 加载本地模型
            print(f"尝试加载本地模型: {self.model_path}")
            self.embedding_model = SentenceTransformer(
                self.model_path,
                device='cpu'
            )

            # 验证模型加载成功
            if hasattr(self.embedding_model, 'encode'):
                self.use_vector_search = True
                print(f"本地模型加载成功: {self.model_path}")

                # 初始化知识库向量
                self._init_knowledge_embeddings()
                return True
            else:
                raise RuntimeError("加载的模型不包含encode方法，可能不是有效的SentenceTransformer模型")

        except Exception as e:
            print(f"加载本地模型失败: {str(e)}")
            print("将使用关键词检索模式")
            self.embedding_model = None
            self.use_vector_search = False
            return False

    def _init_knowledge_embeddings(self):
        """使用本地模型初始化知识库向量嵌入"""
        if not self.embedding_model:
            return

        try:
            # 从知识库提取文本内容
            sections = self.knowledge_base.get_all_sections()
            for title, content in sections.items():
                self.knowledge_texts.append(f"{title}\n{content}")

            # 使用本地模型创建向量嵌入
            print(f"使用本地模型生成知识库向量...")
            self.knowledge_embeddings = self.embedding_model.encode(self.knowledge_texts)
            print(f"知识库向量嵌入初始化完成，共{len(self.knowledge_texts)}个片段")
        except Exception as e:
            print(f"初始化知识库向量嵌入失败: {str(e)}")
            self.use_vector_search = False

    def _search_knowledge(self, query, top_n=3):
        """搜索相关知识库内容（向量检索优先）"""
        # 向量检索（使用本地模型）
        if self.use_vector_search and self.embedding_model and self.knowledge_embeddings is not None:
            try:
                query_embedding = self.embedding_model.encode([query])
                similarities = cosine_similarity(query_embedding, self.knowledge_embeddings).flatten()
                top_indices = similarities.argsort()[-top_n:][::-1]

                results = []
                for idx in top_indices:
                    if similarities[idx] > 0.3:
                        results.append({
                            "content": self.knowledge_texts[idx],
                            "similarity": float(similarities[idx])
                        })
                return results if results else self._keyword_search(query, top_n)
            except Exception as e:
                print(f"向量检索出错: {str(e)}")
                return self._keyword_search(query, top_n)

        # 关键词检索（备用）
        return self._keyword_search(query, top_n)

    def _keyword_search(self, query, top_n=3):
        """关键词检索"""
        return self.knowledge_base.search(query, top_n)

    def chat(self, question):
        """HR模式对话处理"""
        try:
            # 搜索相关知识库内容
            knowledge_results = self._search_knowledge(question)

            if not knowledge_results:
                return "抱歉，我无法回答这个问题。建议您直接联系人力资源部获取详细信息，联系邮箱：hr@company.com"

            # 构建HR提示词
            prompt = self._generate_hr_prompt(question, knowledge_results)

            # 调用大模型生成回答
            answer = self.llm_api.get_answer(prompt, history=[])
            return answer

        except Exception as e:
            print(f"HR模式对话处理异常: {str(e)}")
            return "抱歉，处理您的问题时发生错误，请稍后再试"

    def _generate_hr_prompt(self, query, knowledge_results):
        """生成结合知识库的HR提示词"""
        # 构建知识库上下文
        knowledge_context = "\n\n".join([f"相关制度：{item['content'][:500]}..." for item in knowledge_results[:2]])

        # 构建完整提示
        return f"{self.hr_prompt}\n\n知识库参考内容：\n{knowledge_context}\n\n员工问题：{query}\n\nHR回答："

    def verify_model(self):
        """验证本地模型是否正常工作"""
        if not self.embedding_model:
            return False, "模型未加载"

        try:
            # 测试模型编码功能
            test_embedding = self.embedding_model.encode(["测试文本"])
            return True, f"模型验证成功，向量维度: {len(test_embedding[0])}"
        except Exception as e:
            return False, f"模型验证失败: {str(e)}"

    def get_knowledge_sections(self):
        """获取知识库章节列表"""
        return self.knowledge_base.get_all_sections().keys()