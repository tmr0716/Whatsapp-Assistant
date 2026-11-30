import os
import json
from typing import Optional, Any
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import httpx
from google import genai
from dotenv import load_dotenv

load_dotenv()

app = FastAPI(title="WhatsApp Business Assistant API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

DEFAULT_STORE: dict[str, Any] = {
    "faqs": [
        {"id": 1, "question": "Delivery charges", "answer": "Free delivery on orders above ₹499. Standard delivery is ₹49."},
        {"id": 2, "question": "Working hours", "answer": "Assistant works 24/7; live support is Mon–Sat, 9 AM to 7 PM."},
        {"id": 3, "question": "Return policy", "answer": "Unused items can be returned or exchanged within 7 days of delivery."},
    ],
    "products": [
        {"id": 1, "name": "Classic Studio Hoodie", "price_inr": 1299, "stock_count": 18},
        {"id": 2, "name": "Minimal Desk Mat", "price_inr": 599, "stock_count": 25},
        {"id": 3, "name": "Smart Bottle 750ml", "price_inr": 799, "stock_count": 12},
    ],
    "orders": [],
    "bookings": [],
    "chats": [],
}

MEMORY_FALLBACK: dict[str, Any] = json.loads(json.dumps(DEFAULT_STORE))


def _redis_configured() -> bool:
    return bool(os.getenv("UPSTASH_REDIS_REST_URL") and os.getenv("UPSTASH_REDIS_REST_TOKEN"))


def load_store() -> dict[str, Any]:
    if not _redis_configured():
        return MEMORY_FALLBACK

    url = os.environ["UPSTASH_REDIS_REST_URL"].rstrip("/")
    token = os.environ["UPSTASH_REDIS_REST_TOKEN"]
    headers = {"Authorization": f"Bearer {token}"}

    with httpx.Client(timeout=10.0) as client:
        res = client.get(f"{url}/get/wa_assistant_store", headers=headers)
        res.raise_for_status()
        raw = res.json().get("result")

    if not raw:
        save_store(DEFAULT_STORE)
        return json.loads(json.dumps(DEFAULT_STORE))

    data = json.loads(raw) if isinstance(raw, str) else raw
    for k, v in DEFAULT_STORE.items():
        data.setdefault(k, json.loads(json.dumps(v)))
    return data


def save_store(data: dict[str, Any]) -> None:
    if not _redis_configured():
        MEMORY_FALLBACK.clear()
        MEMORY_FALLBACK.update(data)
        return

    url = os.environ["UPSTASH_REDIS_REST_URL"].rstrip("/")
    token = os.environ["UPSTASH_REDIS_REST_TOKEN"]
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    with httpx.Client(timeout=10.0) as client:
        res = client.post(
            f"{url}/set/wa_assistant_store",
            headers=headers,
            json=json.dumps(data),
        )
        res.raise_for_status()


def _next_id(items: list[dict[str, Any]]) -> int:
    return (max((int(x.get("id", 0)) for x in items), default=0)) + 1


class MessageRequest(BaseModel):
    customer_phone: str = "+91 98765 43210"
    message: str


class OrderCreate(BaseModel):
    customer_phone: str
    item_name: str
    quantity: int = 1


class BookingCreate(BaseModel):
    customer_phone: str
    service_name: str
    slot_time: str


class FaqCreate(BaseModel):
    question: str
    answer: str


@app.get("/api/health")
def health():
    return {"status": "ok", "storage": "upstash_redis" if _redis_configured() else "memory_fallback"}


@app.get("/api/webhook/whatsapp")
def verify_webhook(
    hub_mode: Optional[str] = Query(default=None, alias="hub.mode"),
    hub_verify_token: Optional[str] = Query(default=None, alias="hub.verify_token"),
    hub_challenge: Optional[str] = Query(default=None, alias="hub.challenge"),
):
    expected_token = os.getenv("WHATSAPP_VERIFY_TOKEN", "wa_verify_token")
    if hub_mode == "subscribe" and hub_verify_token == expected_token and hub_challenge:
        return int(hub_challenge) if hub_challenge.isdigit() else hub_challenge
    raise HTTPException(status_code=403, detail="Webhook verification failed")


@app.get("/api/dashboard")
def get_dashboard():
    store = load_store()
    orders = list(reversed(store["orders"]))
    bookings = list(reversed(store["bookings"]))
    faqs = store["faqs"]
    products = store["products"]
    chats = store["chats"][-60:]

    return {
        "stats": {
            "orders_count": len(orders),
            "bookings_count": len(bookings),
            "faqs_count": len(faqs),
        },
        "orders": orders,
        "bookings": bookings,
        "faqs": faqs,
        "products": products,
        "chats": chats,
    }


@app.post("/api/chat/simulate")
def simulate_whatsapp_message(payload: MessageRequest):
    user_msg = payload.message.strip()
    phone = payload.customer_phone.strip() or "+91 98765 43210"
    if not user_msg:
        raise HTTPException(status_code=400, detail="Message cannot be empty")

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise HTTPException(status_code=500, detail="GEMINI_API_KEY is not configured")

    store = load_store()
    store["chats"].append({
        "id": _next_id(store["chats"]),
        "customer_phone": phone,
        "sender_role": "customer",
        "message_text": user_msg,
    })

    prompt = f"""
You are a helpful 24/7 WhatsApp Business Assistant.
Answer customer questions concisely in WhatsApp style using the FAQs and product catalog below.

FAQS:
{json.dumps(store["faqs"])}

PRODUCTS:
{json.dumps(store["products"])}

CUSTOMER MESSAGE ({phone}):
"{user_msg}"

Reply clearly and politely in 2-4 short sentences.
"""
    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
    )
    reply_text = (response.text or "").strip() or "Thanks for reaching out! How can I help with FAQs, orders, or bookings?"

    store["chats"].append({
        "id": _next_id(store["chats"]),
        "customer_phone": phone,
        "sender_role": "assistant",
        "message_text": reply_text,
    })
    save_store(store)

    return {"reply": reply_text}


@app.post("/api/orders")
def create_order(payload: OrderCreate):
    qty = max(1, payload.quantity)
    store = load_store()
    matched = next((p for p in store["products"] if p["name"].lower() == payload.item_name.strip().lower()), None)
    unit_price = int(matched["price_inr"]) if matched else 499

    order = {
        "id": _next_id(store["orders"]),
        "customer_phone": payload.customer_phone.strip(),
        "item_name": payload.item_name.strip(),
        "quantity": qty,
        "total_inr": unit_price * qty,
        "status": "Confirmed",
    }
    store["orders"].append(order)
    save_store(store)
    return order


@app.post("/api/bookings")
def create_booking(payload: BookingCreate):
    store = load_store()
    booking = {
        "id": _next_id(store["bookings"]),
        "customer_phone": payload.customer_phone.strip(),
        "service_name": payload.service_name.strip(),
        "slot_time": payload.slot_time.strip(),
        "status": "Booked",
    }
    store["bookings"].append(booking)
    save_store(store)
    return booking


@app.post("/api/faqs")
def create_faq(payload: FaqCreate):
    store = load_store()
    faq = {
        "id": _next_id(store["faqs"]),
        "question": payload.question.strip(),
        "answer": payload.answer.strip(),
    }
    store["faqs"].append(faq)
    save_store(store)
    return faq
