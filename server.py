from flask import Flask, request, jsonify
from flask_cors import CORS
import json
import os
import threading
from datetime import datetime, timedelta
from apscheduler.schedulers.background import BackgroundScheduler
import sys

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from scraper.tapology import fetch_full_schedule, build_fight_schedule
from tracker.live_tracker import LiveFightTracker
from caller.twilio_caller import send_alarm_to_subscribers

app = Flask(__name__)
CORS(app)

# ─── In-memory DB (swap for SQLite/Postgres in production) ───
users = {}       # { phone: { phone, name, alarms: [fight_id] } }
schedule = []    # loaded from schedule.json
active_tracker = None

DB_PATH = "schedule.json"

# ─── Load schedule ───
def load_schedule():
    global schedule
    if os.path.exists(DB_PATH):
        with open(DB_PATH) as f:
            schedule = json.load(f)
        print(f"[API] Loaded {len(schedule)} events from schedule.json")
    else:
        print("[API] No schedule found, fetching...")
        schedule = fetch_full_schedule()

# ─── Fight ended callback ───
def on_fight_ended(fight, next_fight):
    """Triggered by tracker when a fight ends — fires Twilio calls"""
    all_subs = []
    for phone, user in users.items():
        for alarm_fight_id in user.get("alarms", []):
            all_subs.append({
                "phone": phone,
                "fight_id": alarm_fight_id,
                "event_name": "the card"
            })
    send_alarm_to_subscribers(fight, next_fight, all_subs)

# ─── Start live tracker for a specific event ───
def start_tracker(event_name: str, fights: list):
    global active_tracker
    if active_tracker and active_tracker.running:
        active_tracker.stop()
    active_tracker = LiveFightTracker(event_name, fights, on_fight_ended)
    t = threading.Thread(target=active_tracker.start, daemon=True)
    t.start()
    print(f"[API] Tracker started for {event_name}")

# ─── Scheduler — refreshes schedule daily, auto-starts tracker on fight night ───
scheduler = BackgroundScheduler()

@scheduler.scheduled_job("cron", hour=10, minute=0)
def daily_schedule_refresh():
    print("[Scheduler] Daily schedule refresh...")
    fetch_full_schedule()
    load_schedule()

@scheduler.scheduled_job("interval", minutes=5)
def check_if_fight_night():
    """Check if any event starts within the next 2 hours — if so, start tracker"""
    now = datetime.utcnow()
    for event in schedule:
        card_start_str = event.get("card_start_utc")
        if not card_start_str:
            continue
        try:
            card_start = datetime.fromisoformat(card_start_str)
            diff = (card_start - now).total_seconds() / 60
            if 0 <= diff <= 120:
                if not active_tracker or not active_tracker.running:
                    print(f"[Scheduler] Fight night detected: {event['name']}")
                    start_tracker(event["name"], event.get("fights", []))
        except:
            pass

# ═══════════════════════════════════════════
# API ROUTES
# ═══════════════════════════════════════════

@app.route("/")
def index():
    return jsonify({"status": "FightAlarm API running", "events": len(schedule)})

# ── Get all upcoming events + fights ──
@app.route("/events", methods=["GET"])
def get_events():
    return jsonify(schedule)

# ── Register a user ──
@app.route("/register", methods=["POST"])
def register():
    data = request.json
    phone = data.get("phone")
    if not phone:
        return jsonify({"error": "Phone number required"}), 400
    if phone not in users:
        users[phone] = {"phone": phone, "name": data.get("name", ""), "alarms": []}
    return jsonify({"ok": True, "user": users[phone]})

# ── Set alarm for a fight ──
@app.route("/alarm", methods=["POST"])
def set_alarm():
    data = request.json
    phone = data.get("phone")
    fight_id = data.get("fight_id")

    if not phone or not fight_id:
        return jsonify({"error": "phone and fight_id required"}), 400
    if phone not in users:
        return jsonify({"error": "User not registered"}), 404

    alarms = users[phone]["alarms"]
    if fight_id not in alarms:
        alarms.append(fight_id)

    return jsonify({"ok": True, "alarms": alarms})

# ── Remove alarm ──
@app.route("/alarm", methods=["DELETE"])
def remove_alarm():
    data = request.json
    phone = data.get("phone")
    fight_id = data.get("fight_id")

    if phone in users and fight_id in users[phone]["alarms"]:
        users[phone]["alarms"].remove(fight_id)

    return jsonify({"ok": True})

# ── Get user's alarms ──
@app.route("/alarms/<phone>", methods=["GET"])
def get_alarms(phone):
    user = users.get(phone)
    if not user:
        return jsonify({"error": "Not found"}), 404
    return jsonify(user)

# ── Manually trigger tracker (admin) ──
@app.route("/admin/start-tracker", methods=["POST"])
def admin_start_tracker():
    data = request.json
    event_name = data.get("event_name")
    fights = data.get("fights", [])
    start_tracker(event_name, fights)
    return jsonify({"ok": True, "message": f"Tracker started for {event_name}"})

# ── Force refresh schedule ──
@app.route("/admin/refresh-schedule", methods=["POST"])
def admin_refresh():
    fetch_full_schedule()
    load_schedule()
    return jsonify({"ok": True, "events": len(schedule)})

# ── Tracker status ──
@app.route("/admin/tracker-status", methods=["GET"])
def tracker_status():
    if active_tracker:
        return jsonify({
            "running": active_tracker.running,
            "event": active_tracker.event_name,
            "completed_fights": len(active_tracker.completed_fights),
            "total_fights": len(active_tracker.fights),
        })
    return jsonify({"running": False})


if __name__ == "__main__":
    load_schedule()
    scheduler.start()
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", 5000)), debug=False)
