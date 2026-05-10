import os
from twilio.rest import Client
from datetime import datetime

# Load from environment variables (set these in Railway)
TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID")
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN")
TWILIO_FROM_NUMBER = os.getenv("TWILIO_FROM_NUMBER")  # Your Twilio number e.g. +12345678901

client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)


def make_alarm_call(to_number: str, fighter1: str, fighter2: str, event_name: str):
    """
    Call a user's phone to alert them a fight is about to start.
    Uses TwiML to speak a message when they pick up.
    """
    message = (
        f"Fight alarm. {fighter1} versus {fighter2} "
        f"is walking out now at {event_name}. "
        f"Your fight is starting. Good luck staying awake."
    )

    twiml = f"""
    <Response>
        <Say voice="alice" language="en-GB">
            {message}
        </Say>
        <Pause length="1"/>
        <Say voice="alice" language="en-GB">
            {message}
        </Say>
    </Response>
    """

    try:
        call = client.calls.create(
            to=to_number,
            from_=TWILIO_FROM_NUMBER,
            twiml=twiml,
        )
        print(f"[Caller] ✅ Called {to_number} — SID: {call.sid}")
        return call.sid
    except Exception as e:
        print(f"[Caller] ❌ Failed to call {to_number}: {e}")
        return None


def send_alarm_to_subscribers(fight: dict, next_fight: dict, subscribers: list):
    """
    Called by the tracker when a fight ends.
    Fires calls to everyone subscribed to the next fight.
    
    subscribers: list of dicts like {"phone": "+447...", "fight_id": "f2"}
    """
    if not next_fight:
        print("[Caller] No next fight — card is over.")
        return

    next_fight_id = next_fight["id"]
    targets = [s for s in subscribers if s["fight_id"] == next_fight_id]

    print(f"[Caller] {len(targets)} subscribers to call for {next_fight['fighter1']} vs {next_fight['fighter2']}")

    for sub in targets:
        make_alarm_call(
            to_number=sub["phone"],
            fighter1=next_fight["fighter1"],
            fighter2=next_fight["fighter2"],
            event_name=sub.get("event_name", "the fight card"),
        )


def test_call(to_number: str):
    """Test that Twilio is working"""
    make_alarm_call(
        to_number=to_number,
        fighter1="Islam Makhachev",
        fighter2="Charles Oliveira",
        event_name="UFC 314"
    )


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        test_call(sys.argv[1])
    else:
        print("Usage: python caller.py +447XXXXXXXXX")
