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
            max_iterations=20,
            early_stopping_method="generate",
        )

    @staticmethod
    def _extract_payload_text(payload: dict) -> str:
        """Support both old/new payload schemas for backward compatibility.
        Priority: merged_text (pre-merged at ingest) > text > content > body > title
        """
        if not isinstance(payload, dict):
            return ""

        return (
            payload.get("merged_text")      # NEW: Pre-merged context from ingest (Option B)
            or payload.get("text")
            or payload.get("content")
            or payload.get("body")
            or payload.get("title")
            or ""
        )

    def _repair_index(self, field_name: str, schema_type):
        """Tự động sửa lỗi thiếu Index khi phát hiện trong quá trình query."""
        try:
            from qdrant_client.models import PayloadSchemaType
            self.logger.info(f"🔧 Đang tự động sửa Index cho trường: {field_name}")
            self.qdrant_client.create_payload_index(
                collection_name=self.collection_name,
                field_name=field_name,
                field_schema=schema_type,
                wait=True
            )
            self.logger.info(f"✅ Đã tự động sửa xong Index cho: {field_name}")
        except Exception as e:
            self.logger.error(f"❌ Không thể tự động sửa Index: {str(e)}")

    @staticmethod
    def _tokenize(text: str):
        return set(re.findall(r"\w+", (text or "").lower(), flags=re.UNICODE))

    def _expand_context(self, payload: dict, window_size: int = 0) -> str:
        """
        Use pre-merged context from ingest (Option B).
        window_size parameter kept for compatibility but ignored.
        No scroll calls - zero query-time latency.
        """
        return self._extract_payload_text(payload)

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
            return None

        ranked_results = self._rerank_results(normalized_query, filtered_results, top_k=5)

        if not ranked_results:
            return None

        response_lines = []
        for rank, (final_score, dense_score, keyword_score, doc) in enumerate(ranked_results, start=1):
            payload = doc.payload or {}
            title = payload.get("title") or payload.get("filename") or "N/A"
            
            # Sử dụng _expand_context để lấy thêm nội dung lân cận (±1 chunk)
            text = self._expand_context(payload, window_size=1)
            
            section = payload.get("section") or payload.get("path") or ""
            source = payload.get("filename") or payload.get("url") or "unknown"

            # 3c: preview 500 chars, cut at sentence boundary
            preview = text.replace("\n", " ").strip()
            if len(preview) > 500:
                cut = preview[:500]
                last_end = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "), cut.rfind("; "))
                preview = (cut[:last_end + 1] if last_end > 200 else cut) + "..."

            section_info = f" | section: {section}" if section else ""

            response_lines.append(
                f"[{rank}] {title}{section_info} | source: {source} | dense={dense_score:.3f}, lexical={keyword_score:.3f}, final={final_score:.3f}\n{preview}"
            )

        res_final = "\n\n".join(response_lines)
        self.logger.info("query_qdrant: %s raw hits, %s filtered hits, %s reranked hits", len(results), len(filtered_results), len(ranked_results))
        return res_final

    def _get_top_dense_score(self, query: str) -> float:
        """Lấy dense score cao nhất từ kết quả search (dùng để quyết định có log unanswered hay không)."""
        normalized_query = query.lower().strip()
        query_vector = convert_to_vector(normalized_query)
        search_response = self.qdrant_client.query_points(
            collection_name=self.collection_name,
            query=query_vector.tolist(),
            limit=5
        )
        results = search_response.points if hasattr(search_response, "points") else search_response
        if not results:
            return 0.0
        scores = [float(getattr(doc, "score", 0.0) or 0.0) for doc in results]
        return max(scores) if scores else 0.0

    def generate_response(self, user_message: str, conversation: list):
        """
        Xử lý đồng tham chiếu + tạo prompt + chạy LLM.
        """
        # First, try to query Qdrant directly to check if we have data
        # (This is a simplified approach, usually the Agent decides when to call the tool)
        search_res = self.query_qdrant(user_message)
        
        # Kiểm tra top dense score để quyết định có đủ tin cậy trả lời hay không
        MIN_DENSE_THRESHOLD = 0.35
        top_dense_score = self._get_top_dense_score(user_message)
        
        if search_res is None or top_dense_score < MIN_DENSE_THRESHOLD:
            # Document not found or low confidence, log the question if it's meaningful
            if self.llm.is_meaningful(user_message):
                from database import SessionLocal, UnansweredQuestion
                db = SessionLocal()
                try:
                    existing = db.query(UnansweredQuestion).filter(UnansweredQuestion.question == user_message).first()
                    if not existing:
                        new_q = UnansweredQuestion(question=user_message)
                        db.add(new_q)
                        db.commit()
                        logging.info(f"📝 Logged unanswered question (top_dense={top_dense_score:.3f}): {user_message}")
                except Exception as e:
                    logging.error(f"Failed to log unanswered question: {e}")
                    db.rollback()
                finally:
                    db.close()
            return "Xin lỗi, tôi không tìm thấy thông tin phù hợp trong cơ sở dữ liệu để trả lời bạn. Câu hỏi của bạn đã được ghi nhận để quản trị viên cập nhật."

        prompt = self.build_prompt(conversation, user_message)
        try:
            result = self.agent.run(prompt)
        except Exception as e:
            logging.error(f"Agent run failed, falling back to direct answer: {str(e)}")
            result = ""

        # Agent stopped / failed (max iterations, parsing loop, ...):
        # fallback to single direct LLM call with pre-retrieved context
        # instead of returning empty / busy message.
        if not result or "agent stopped" in result.lower():
            if result:
                self.logger.info("Agent stopped early, using fallback with search_res")
            try:
                fallback_prompt = self.build_prompt(
                    conversation, user_message, retrieved_text=search_res or ""
                )
                # Direct answer mode: no tool calls, answer from SECTION C.
                fallback_prompt += (
                    "\nCHẾ ĐỘ TRẢ LỜI TRỰC TIẾP: Dựa vào SECTION C ở trên để trả lời "
                    "câu hỏi, KHÔNG gọi tool QdrantQuery nữa. Bắt đầu bằng 'Final Answer:'."
                )
                return self.llm.call_gemini_api(fallback_prompt)
            except Exception as e:
                logging.error(f"Fallback direct answer failed: {str(e)}")
                return "Hệ thống đang bận, vui lòng thử lại sau."
        return result

    def build_prompt(self, conversation, user_message, retrieved_text=""):
        return build_prompt_from_conversation(conversation, retrieved_text, user_message)
