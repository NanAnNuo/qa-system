import os
import re
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


class HRKnowledgeBase:
    def __init__(self, knowledge_path="公司制度知识库.md"):
        """初始化HR知识库"""
        self.knowledge_path = knowledge_path
        self.sections = {}
        self.chapter_titles = []
        self.chapter_contents = []
        # 初始化TF-IDF向量化器
        self.vectorizer = TfidfVectorizer(
            ngram_range=(1, 2),
            min_df=1,
            max_df=0.9,
            stop_words="english"
        )
        self.tfidf_matrix = None

        # 加载并处理知识库
        self._load_knowledge()
        self._build_index()

    def _load_knowledge(self):
        """加载并解析知识库文件"""
        try:
            if not os.path.exists(self.knowledge_path):
                raise FileNotFoundError(f"知识库文件不存在: {self.knowledge_path}")

            with open(self.knowledge_path, "r", encoding="utf-8") as f:
                content = f.read()

            # 使用正则表达式解析markdown格式的知识库
            pattern = re.compile(r'(#{1,4} .+?)\n([\s\S]+?)(?=#{1,4} |$)', re.MULTILINE)
            matches = pattern.findall(content)

            for title, content in matches:
                # 清理标题和内容
                title = title.strip()
                content = re.sub(r'\n+', '\n', content.strip())
                self.sections[title] = content

                # 用于检索的章节列表
                self.chapter_titles.append(title)
                self.chapter_contents.append(content)

            print(f"成功加载 {len(self.sections)} 个章节")

        except Exception as e:
            print(f"加载知识库失败: {str(e)}")

    def _build_index(self):
        """构建TF-IDF索引，用于知识库检索"""
        if self.chapter_contents:
            try:
                self.tfidf_matrix = self.vectorizer.fit_transform(self.chapter_contents)
                print(f"TF-IDF索引构建完成，特征词数量: {len(self.vectorizer.get_feature_names_out())}")
            except Exception as e:
                print(f"构建TF-IDF索引失败: {str(e)}")
                self.tfidf_matrix = None

    def search(self, query, top_n=3):
        """搜索知识库，返回最相关的内容"""
        if self.tfidf_matrix is None or self.tfidf_matrix.nnz == 0:
            return self._keyword_fallback_search(query, top_n)

        try:
            # 将查询转换为TF-IDF向量
            query_vec = self.vectorizer.transform([query])

            # 计算余弦相似度
            similarities = cosine_similarity(query_vec, self.tfidf_matrix).flatten()

            # 获取相似度最高的前N个结果
            top_indices = similarities.argsort()[-top_n:][::-1]

            results = []
            for idx in top_indices:
                if similarities[idx] > 0.08:  # 降低阈值提高召回率
                    results.append({
                        "title": self.chapter_titles[idx],
                        "content": self.chapter_contents[idx],
                        "similarity": float(similarities[idx])
                    })


            return results if results else self._keyword_fallback_search(query, top_n)

        except Exception as e:
            print(f"搜索知识库失败: {str(e)}")
            return self._keyword_fallback_search(query, top_n)

    def _keyword_fallback_search(self, query, top_n=3):
        """关键词直接匹配备用方案"""
        results = []
        query_words = query.lower().split()
        if not query_words:
            return results

        for title, content in zip(self.chapter_titles, self.chapter_contents):
            # 检查标题和内容中是否包含查询关键词
            if any(word in title.lower() or word in content.lower() for word in query_words):
                results.append({
                    "title": title,
                    "content": content,
                    "similarity": 0.08
                })
                if len(results) >= top_n:
                    break

        return results

    def get_section(self, title):
        """获取指定章节的内容"""
        return self.sections.get(title, "")

    def get_all_sections(self):
        """获取所有章节标题和内容"""
        return self.sections.copy()

    def get_chapter_titles(self):
        """获取所有章节标题"""
        return self.chapter_titles.copy()

    def get_chapter_contents(self):
        """获取所有章节内容"""
        return self.chapter_contents.copy()