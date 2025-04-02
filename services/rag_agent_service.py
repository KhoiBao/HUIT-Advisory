from qdrant_client import QdrantClient
from qdrant_client.models import VectorParams, Distance
from langchain.agents import Tool, initialize_agent, AgentType
from services.vector_service import convert_to_vector
from services.config_service import config
from services.gemini_service import GeminiLLM
from services.prompt_service import build_prompt_from_conversation, save_prompt_to_log
import logging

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
            verbose=True,
            handle_parsing_errors=True
        )

    def query_qdrant(self, query: str) -> str:
        """
        Truy vấn Qdrant để lấy dữ liệu liên quan.
        """
        self.logger.info("query >> %s", query)
        query_vector = convert_to_vector(query.lower().strip())
        results = self.qdrant_client.search(
            collection_name=self.collection_name,
            query_vector=query_vector,
            limit=10,
            score_threshold=0.5
        )
        res_final = "\n".join([
            f"{doc.payload.get('title', 'N/A')}: {doc.payload.get('content', 'N/A')}"
            for doc in results
        ])
        print("query_qdrant", len(results))
        return res_final

    def generate_response(self, user_message: str, conversation: list):
        """
        Xử lý đồng tham chiếu + tạo prompt + chạy LLM.
        """
        try:
            prompt = self.build_prompt(conversation, user_message)
            return self.agent.run(prompt)
        except Exception as e:
            logging.error("err >> ", e)
            if "iteration limit" in str(e).lower():
                return """
                Final Answer: Chào bạn! Tôi không tìm thấy thông tin về yêu cầu của bạn trong cơ sở tri thức của tôi. Bạn có muốn hỏi về sản phẩm khác hoặc cần hỗ trợ thêm không?
                """
            raise e

    def build_prompt(self, conversation, user_message):
        return build_prompt_from_conversation(conversation, "", user_message)