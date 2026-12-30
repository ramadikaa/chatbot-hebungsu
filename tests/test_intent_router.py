import pytest

from app.routers.intent_router import IntentRouter


router = IntentRouter()


@pytest.mark.parametrize(
    "message,expected_intent",
    [
        ("menu", "MENU"),
        ("BANTUAN", "HELP"),
        ("kembali", "BACK"),
        ("mulai", "START"),
        ("batal", "CANCEL"),
        ("admin", "ADMIN"),
        ("Assalamualaikum, pagi pak", "START"),
        ("terima kasih", "THANKS"),
        ("1", "CATALOG"),
        ("2", "ORDER"),
        ("3", "B2B"),
        ("4", "LOCATION"),
        ("5", "PAYMENT"),
        ("6", "PROMO"),
        ("7", "AI_QA"),
        ("8", "ADMIN"),
        ("daftar harga hari ini", "CATALOG"),
        ("mau pesan daging", "ORDER"),
        ("ada promo ga hari ini?", "PROMO"),
        ("buat warung makan soto", "B2B"),
        ("alamat lapak dan gudang dimana?", "LOCATION"),
        ("bisa bayar transfer atau cod?", "PAYMENT"),
        ("saya bayar cod yaa", "PAYMENT_COD_CHOICE"),
        ("bayar di tempat aja", "PAYMENT_COD_CHOICE"),
        ("tolong hubungkan saya dengan admin", "ADMIN"),
        ("info sengkel", "PRODUCT_DETAIL"),
        ("minimal beli berapa?", "FAQ"),
        ("daging yang enak buat rendang apa ya?", "FAQ"),
        ("daging yang enak untuk tahun baruan apa ya?", "UNKNOWN"),
    ],
)
def test_classify_intent(message, expected_intent):
    result = router.classify(message)
    assert result["intent"] == expected_intent


def test_unknown_message_routes_to_ai():
    result = router.classify("resep bumbu soto daging biar wangi")
    assert result["intent"] == "UNKNOWN"
    assert result["source"] == "ai"


def test_empty_message():
    result = router.classify("   ")
    assert result["intent"] == "UNKNOWN"
    assert result["source"] == "fallback"
