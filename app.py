import os
import sqlite3
import logging
from datetime import datetime, timezone

import requests
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application, CallbackQueryHandler, CommandHandler, ContextTypes
)

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    level=logging.INFO
)
log = logging.getLogger("channel-manager")

BOT_TOKEN = os.environ["BOT_TOKEN"]
ADMIN_ID = int(os.environ["ADMIN_ID"])
DATABASE_PATH = os.getenv("DATABASE_PATH", "data/clients.db")

WA_ACCESS_TOKEN = os.getenv("WA_ACCESS_TOKEN", "")
WA_PHONE_NUMBER_ID = os.getenv("WA_PHONE_NUMBER_ID", "")
WA_API_VERSION = os.getenv("WA_API_VERSION", "v23.0")
WA_TEMPLATE_NAME = os.getenv("WA_TEMPLATE_NAME", "channel_invitation")
WA_TEMPLATE_LANGUAGE = os.getenv("WA_TEMPLATE_LANGUAGE", "fr")
CHANNEL_URL = os.getenv("CHANNEL_URL", "")

def db():
    Path(DATABASE_PATH).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DATABASE_PATH)
    con.execute("""
        CREATE TABLE IF NOT EXISTS clients (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            phone TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            opted_in INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        )
    """)
    con.commit()
    return con

def is_admin(update: Update) -> bool:
    user = update.effective_user
    return bool(user and user.id == ADMIN_ID)

async def deny(update: Update):
    if update.callback_query:
        await update.callback_query.answer("Accès réservé à l'administrateur.", show_alert=True)
    elif update.effective_message:
        await update.effective_message.reply_text("Accès réservé à l'administrateur.")

def menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("👥 Clients enregistrés", callback_data="clients")],
        [InlineKeyboardButton("➕ Ajouter un client autorisé", callback_data="help_add")],
        [InlineKeyboardButton("📨 Envoyer une invitation", callback_data="choose_client")],
        [InlineKeyboardButton("📊 Statistiques", callback_data="stats")],
    ])

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update):
        return await deny(update)
    await update.message.reply_text(
        "CHANNEL MANAGER — panneau privé\n\n"
        "Les invitations sont envoyées uniquement aux contacts ayant accepté "
        "de recevoir ce message. Le destinataire choisit lui-même de suivre la chaîne.",
        reply_markup=menu()
    )

async def add_client(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update):
        return await deny(update)
    if len(context.args) < 3:
        await update.message.reply_text(
            "Format : /add +509XXXXXXXX Nom oui\n"
            "Utilise le dernier argument « oui » uniquement si la personne a accepté "
            "de recevoir une invitation WhatsApp."
        )
        return
    phone = context.args[0].strip()
    consent = context.args[-1].lower() == "oui"
    name = " ".join(context.args[1:-1]).strip()
    if not name or not phone.startswith("+") or not phone[1:].isdigit():
        await update.message.reply_text("Numéro invalide ou nom manquant. Utilise le format international +509...")
        return
    if not consent:
        await update.message.reply_text("Client non ajouté : consentement WhatsApp requis.")
        return
    con = db()
    try:
        con.execute(
            "INSERT INTO clients(phone, name, opted_in, created_at) VALUES (?, ?, 1, ?)",
            (phone, name, datetime.now(timezone.utc).isoformat())
        )
        con.commit()
        await update.message.reply_text(f"Client autorisé ajouté : {name} ({phone})")
    except sqlite3.IntegrityError:
        await update.message.reply_text("Ce numéro est déjà enregistré.")
    finally:
        con.close()

async def send_invitation(phone: str):
    if not all([WA_ACCESS_TOKEN, WA_PHONE_NUMBER_ID, CHANNEL_URL]):
        raise RuntimeError("Variables WA_ACCESS_TOKEN, WA_PHONE_NUMBER_ID et CHANNEL_URL requises.")
    url = f"https://graph.facebook.com/{WA_API_VERSION}/{WA_PHONE_NUMBER_ID}/messages"
    headers = {
        "Authorization": f"Bearer {WA_ACCESS_TOKEN}",
        "Content-Type": "application/json",
    }
    payload = {
        "messaging_product": "whatsapp",
        "to": phone.lstrip("+"),
        "type": "template",
        "template": {
            "name": WA_TEMPLATE_NAME,
            "language": {"code": WA_TEMPLATE_LANGUAGE},
            "components": [{
                "type": "body",
                "parameters": [{"type": "text", "text": CHANNEL_URL}]
            }]
        }
    }
    response = requests.post(url, headers=headers, json=payload, timeout=20)
    if not response.ok:
        raise RuntimeError(f"WhatsApp API {response.status_code}: {response.text[:500]}")
    return response.json()

async def callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update):
        return await deny(update)
    query = update.callback_query
    await query.answer()
    action = query.data

    if action == "help_add":
        await query.edit_message_text(
            "Pour ajouter un contact ayant accepté l'invitation :\n"
            "/add +509XXXXXXXX Nom oui\n\n"
            "Le « oui » confirme que tu as obtenu son accord."
        )
    elif action == "clients":
        con = db()
        rows = con.execute("SELECT id, name, phone FROM clients WHERE opted_in=1 ORDER BY id DESC").fetchall()
        con.close()
        if not rows:
            await query.edit_message_text("Aucun client autorisé enregistré.", reply_markup=menu())
            return
        lines = [f"{i}. {name} — {phone}" for i, name, phone in rows]
        await query.edit_message_text("\n".join(lines), reply_markup=menu())
    elif action == "stats":
        con = db()
        total = con.execute("SELECT COUNT(*) FROM clients WHERE opted_in=1").fetchone()[0]
        con.close()
        await query.edit_message_text(f"Contacts autorisés enregistrés : {total}", reply_markup=menu())
    elif action == "choose_client":
        con = db()
        rows = con.execute("SELECT id, name, phone FROM clients WHERE opted_in=1 ORDER BY name").fetchall()
        con.close()
        if not rows:
            await query.edit_message_text("Aucun contact autorisé. Ajoute d'abord un contact avec /add.", reply_markup=menu())
            return
        buttons = [
            [InlineKeyboardButton(f"{name} — {phone}", callback_data=f"send:{client_id}")]
            for client_id, name, phone in rows
        ]
        buttons.append([InlineKeyboardButton("⬅️ Retour", callback_data="back")])
        await query.edit_message_text("Choisis le destinataire de l'invitation :", reply_markup=InlineKeyboardMarkup(buttons))
    elif action.startswith("send:"):
        client_id = int(action.split(":", 1)[1])
        con = db()
        row = con.execute(
            "SELECT name, phone FROM clients WHERE id=? AND opted_in=1", (client_id,)
        ).fetchone()
        con.close()
        if not row:
            await query.edit_message_text("Contact introuvable ou sans autorisation.", reply_markup=menu())
            return
        name, phone = row
        try:
            await send_invitation(phone)
            await query.edit_message_text(
                f"Invitation envoyée à {name}.\n"
                "Cela ne signifie pas que la personne a suivi la chaîne : elle doit le faire elle-même.",
                reply_markup=menu()
            )
        except Exception as exc:
            log.exception("Invitation send failed")
            await query.edit_message_text(f"Échec de l'envoi : {exc}", reply_markup=menu())
    elif action == "back":
        await query.edit_message_text("Menu principal", reply_markup=menu())

def main():
    db().close()
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("add", add_client))
    app.add_handler(CallbackQueryHandler(callback))
    log.info("Channel Manager démarré.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
