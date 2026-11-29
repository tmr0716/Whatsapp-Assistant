import os
import json
from typing import Optional
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import pymysql
from pymysql.cursors import DictCursor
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


def get_db_connection():
    host = os.getenv("DB_HOST")
    user = os.getenv("DB_USER")
    password = os.getenv("DB_PASSWORD")
    database = os.getenv("DB_NAME", "whatsapp_assistant")
    port = int(os.getenv("DB_PORT", "4000"))

    if not all([host, user, password]):
        raise HTTPException(
            status_code=500,
            detail="Missing MySQL env vars (DB_HOST, DB_USER, DB_PASSWORD).",
        )

    return pymysql.connect(
        host=host,
        user=user,
        password=password,
        database=database,
        port=port,
        cursorclass=DictCursor,
        ssl={"ssl": {}} if os.getenv("DB_SSL", "true").lower() == "true" else None,
        autocommit=True,
    )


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
    return {"status": "ok"}


@app.get("/api/webhook/whatsapp")
def verify_webhook(
    hub_mode: Optional[str] = Query(default=None, alias="hub.mode"),
    hub_verify_token: Optional[str] = Query(default=None, alias="hub.verify_token"),
    hub_challenge: Optional[str] = Query(default=None, alias="hub.challenge"),
):
    expected_token = os.getenv("WHATSAPP_VERIFY_TOKEN", "chiefos_verify_token")
    if hub_mode == "subscribe" and hub_verify_token == expected_token and hub_challenge:
        return int(hub_challenge) if hub_challenge.isdigit() else hub_challenge
    raise HTTPException(status_code=403, detail="Webhook verification failed")


@app.get("/api/dashboard")
def get_dashboard():
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM orders ORDER BY id DESC")
            orders = cur.fetchall()

            cur.execute("SELECT * FROM bookings ORDER BY id DESC")
            bookings = cur.fetchall()

            cur.execute("SELECT * FROM business_faqs ORDER BY id ASC")
            faqs = cur.fetchall()

            cur.execute("SELECT * FROM products ORDER BY id ASC")
            products = cur.fetchall()

            cur.execute("SELECT * FROM chat_logs ORDER BY id ASC LIMIT 60")
            chats = cur.fetchall()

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
    finally:
        conn.close()


@app.post("/api/chat/simulate")
def simulate_whatsapp_message(payload: MessageRequest):
    user_msg = payload.message.strip()
    phone = payload.customer_phone.strip() or "+91 98765 43210"
    if not user_msg:
        raise HTTPException(status_code=400, detail="Message cannot be empty")

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise HTTPException(status_code=500, detail="GEMINI_API_KEY is not configured")

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO chat_logs (customer_phone, sender_role, message_text) VALUES (%s, 'customer', %s)",
                (phone, user_msg),
            )
            cur.execute("SELECT question, answer FROM business_faqs")
            faqs = cur.fetchall()
            cur.execute("SELECT name, price_inr, stock_count FROM products")
            products = cur.fetchall()

        prompt = f"""
You are a helpful 24/7 WhatsApp Business Assistant.
Answer customer questions concisely in WhatsApp style, check stock/pricing from products, and help with orders or bookings.

FAQS:
{json.dumps(faqs)}

PRODUCTS:
{json.dumps(products)}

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

        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO chat_logs (customer_phone, sender_role, message_text) VALUES (%s, 'assistant', %s)",
                (phone, reply_text),
            )

        return {"reply": reply_text}
    finally:
        conn.close()


@app.post("/api/orders")
def create_order(payload: OrderCreate):
    qty = max(1, payload.quantity)
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT price_inr FROM products WHERE LOWER(name) = LOWER(%s) LIMIT 1", (payload.item_name,))
            prod = cur.fetchone()
            unit_price = prod["price_inr"] if prod else 499
            total = unit_price * qty

            cur.execute(
                "INSERT INTO orders (customer_phone, item_name, quantity, total_inr, status) VALUES (%s, %s, %s, %s, 'Confirmed')",
                (payload.customer_phone, payload.item_name, qty, total),
            )
            new_id = cur.lastrowid
            cur.execute("SELECT * FROM orders WHERE id = %s", (new_id,))
            return cur.fetchone()
    finally:
        conn.close()


@app.post("/api/bookings")
def create_booking(payload: BookingCreate):
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO bookings (customer_phone, service_name, slot_time, status) VALUES (%s, %s, %s, 'Booked')",
                (payload.customer_phone, payload.service_name, payload.slot_time),
            )
            new_id = cur.lastrowid
            cur.execute("SELECT * FROM bookings WHERE id = %s", (new_id,))
            return cur.fetchone()
    finally:
        conn.close()


@app.post("/api/faqs")
def create_faq(payload: FaqCreate):
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO business_faqs (question, answer) VALUES (%s, %s)",
                (payload.question, payload.answer),
            )
            new_id = cur.lastrowid
            cur.execute("SELECT * FROM business_faqs WHERE id = %s", (new_id,))
            return cur.fetchone()
    finally:
        conn.close()
