from app.services.admin_service import AdminService
from app.services.conversation_service import ConversationService
from app.services.customer_service import CustomerService
from app.services.fonnte_service import FonnteService
from app.services.knowledge_service import KnowledgeService
from app.services.message_service import MessageService
from app.services.order_service import OrderService
from app.services.product_service import ProductService
from app.services.promo_service import PromoService
from app.services.session_service import SessionService
from app.services.store_status_service import StoreStatusService
from app.services.webhook_processor import WebhookProcessor
from app.services.whatsapp_service import get_whatsapp_provider

# Inisialisasi service bersama PD. Daging Sapi HE Bungsu.
knowledge_service = KnowledgeService()
product_service = ProductService()
promo_service = PromoService()
store_status_service = StoreStatusService()
order_service = OrderService()
customer_service = CustomerService()
session_service = SessionService()
message_service = MessageService()
conversation_service = ConversationService(
    knowledge_service=knowledge_service,
    product_service=product_service,
    promo_service=promo_service,
    order_service=order_service,
    store_status_service=store_status_service,
)
fonnte_service = FonnteService()
whatsapp_provider = get_whatsapp_provider()

admin_service = AdminService(
    customer_service=customer_service,
    message_service=message_service,
    fonnte_service=fonnte_service,
    whatsapp_provider=whatsapp_provider,
    product_service=product_service,
    promo_service=promo_service,
    order_service=order_service,
    knowledge_service=knowledge_service,
)

webhook_processor = WebhookProcessor(
    customer_service=customer_service,
    session_service=session_service,
    message_service=message_service,
    conversation_service=conversation_service,
    admin_service=admin_service,
    fonnte_service=fonnte_service,
    whatsapp_provider=whatsapp_provider,
)
