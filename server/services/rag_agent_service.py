from qdrant_client import QdrantClient
from qdrant_client.models import VectorParams, Distance, HnswConfigDiff
from langchain.agents import Tool, initialize_agent, AgentType
from services.vector_service import convert_to_vector
from services.config_service import config
from services.gemini_service import GeminiLLM
from services.prompt_service import build_prompt_from_conversation
import logging
import re

class RAGAgent:
    logger = logging.getLogger(__name__)
    
    def __init__(self, llm=None):
        # Khởi tạo Qdrant
        self.qdrant_client = QdrantClient(url=config['url'], api_key=config['api_key'])
        self.collection_name = config['collection_name']
        if not self.qdrant_client.collection_exists(collection_name=self.collection_name):
            self.qdrant_client.create_collection(
                collection_name=self.collection_name,
                vectors_config=VectorParams(size=512, distance=Distance.COSINE),
                hnsw_config=HnswConfigDiff(m=16, ef_construct=128)
            )
        # Kiểm tra collection
        if not self.qdrant_client.collection_exists(self.collection_name):
            raise ValueError(f"Collection {self.collection_name} không tồn tại!")
        
        # Sử dụng LLM tùy chỉnh
        self.llm = llm or GeminiLLM()
        
        # Tạo công cụ truy vấn Qdrant
        self.qdrant_tool = Tool(
            name="QdrantQuery",
            func=self.query_qdrant,
            description="Search product information in Qdrant."
        )
        
        # Khởi tạo Agent với tools
        self.agent = initialize_agent(
            tools=[self.qdrant_tool],
            llm=self.llm,
            agent=AgentType.ZERO_SHOT_REACT_DESCRIPTION,
            # verbose=True,
            handle_parsing_errors=True,
            max_iterations=3
        )

    @staticmethod
    def _extract_payload_text(payload: dict) -> str:
        """Support both old/new payload schemas for backward compatibility."""
        if not isinstance(payload, dict):
            return ""

        # New file upload flow stores "text"; older flows may store "content".
        return (
            payload.get("text")
            or payload.get("content")
            or payload.get("body")
            or ""
        )

    @staticmethod
    def _tokenize(text: str):
        return set(re.findall(r"\w+", (text or "").lower(), flags=re.UNICODE))

    def _keyword_overlap_score(self, query: str, text: str) -> float:
        """Simple lexical score to reduce noisy semantic hits."""
        query_terms = self._tokenize(query)
        text_terms = self._tokenize(text)
        if not query_terms or not text_terms:
            return 0.0
        return len(query_terms.intersection(text_terms)) / max(1, len(query_terms))

    def _rerank_results(self, query: str, results, top_k: int = 8):
        """Blend dense score and keyword overlap for better precision."""
        ranked = []
        for doc in results:
            payload = doc.payload or {}
            text = self._extract_payload_text(payload)
            dense_score = float(getattr(doc, "score", 0.0) or 0.0)
            keyword_score = self._keyword_overlap_score(query, text)

            # Weighted blend: favor dense retrieval while penalizing lexical mismatch.
            final_score = (0.75 * dense_score) + (0.25 * keyword_score)
            ranked.append((final_score, dense_score, keyword_score, doc))

        ranked.sort(key=lambda item: item[0], reverse=True)
        return ranked[:top_k]

    def query_qdrant(self, query: str) -> str:
        """
        Truy vấn Qdrant để lấy dữ liệu liên quan.
        """
        self.logger.info("query >> %s", query)
        normalized_query = query.lower().strip()
        query_vector = convert_to_vector(normalized_query)
        search_response = self.qdrant_client.query_points(
            collection_name=self.collection_name,
            query=query_vector.tolist(),
            limit=20
        )
        results = search_response.points if hasattr(search_response, "points") else search_response

        # Filter out very low-confidence matches before reranking.
        min_dense_score = 0.15
        filtered_results = [doc for doc in results if float(getattr(doc, "score", 0.0) or 0.0) >= min_dense_score]

        if not filtered_results:
            self.logger.info("query_qdrant: no results above score threshold")
            return "Không tìm thấy thông tin phù hợp."

        ranked_results = self._rerank_results(normalized_query, filtered_results, top_k=8)

        if not ranked_results:
            return "Không tìm thấy thông tin phù hợp."

        response_lines = []
        for rank, (final_score, dense_score, keyword_score, doc) in enumerate(ranked_results, start=1):
            payload = doc.payload or {}
            title = payload.get("title") or payload.get("filename") or "N/A"
            text = self._extract_payload_text(payload)
            section = payload.get("section") or payload.get("path") or ""
            source = payload.get("filename") or payload.get("url") or "unknown"

            # Keep context concise but informative for the LLM tool output.
            preview = text.replace("\n", " ").strip()
            preview = preview[:800] + ("..." if len(preview) > 800 else "")
            section_info = f" | section: {section}" if section else ""

            response_lines.append(
                f"[{rank}] {title}{section_info} | source: {source} | dense={dense_score:.3f}, lexical={keyword_score:.3f}, final={final_score:.3f}\n{preview}"
            )

        res_final = "\n\n".join(response_lines)
        self.logger.info("query_qdrant: %s raw hits, %s filtered hits, %s reranked hits", len(results), len(filtered_results), len(ranked_results))
        return res_final

    def generate_response(self, user_message: str, conversation: list):
        """
        Xử lý đồng tham chiếu + tạo prompt + chạy LLM.
        """
        prompt = self.build_prompt(conversation, user_message)
        try:
            return self.agent.run(prompt)
        except Exception as e:
            logging.error(f"Error occurred: {str(e)}")
            return "The server is currently overloaded."

    def build_prompt(self, conversation, user_message):
        return build_prompt_from_conversation(conversation, "", user_message)
