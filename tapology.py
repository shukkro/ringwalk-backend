import requests
from bs4 import BeautifulSoup
from datetime import datetime, timedelta
import json
import re
import time

HEADERS = {
    "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15",
    "Accept-Language": "en-GB,en;q=0.9",
}

def get_upcoming_events():
    """Scrape upcoming MMA/Boxing events from Tapology"""
    url = "https://www.tapology.com/fightcenter"
    try:
        r = requests.get(url, headers=HEADERS, timeout=10)
        soup = BeautifulSoup(r.text, "html.parser")
        events = []

        event_links = soup.select("a[href*='/fightcenter/events/']")
        seen = set()
        for link in event_links[:20]:
            href = link.get("href", "")
            if href in seen or not href:
                continue
            seen.add(href)
            name = link.get_text(strip=True)
            if name:
                events.append({"name": name, "url": f"https://www.tapology.com{href}"})

        return events
    except Exception as e:
        print(f"[Tapology] Error fetching events: {e}")
        return []


def get_event_fights(event_url):
    """Get all fights for a specific event with estimated times"""
    try:
        r = requests.get(event_url, headers=HEADERS, timeout=10)
        soup = BeautifulSoup(r.text, "html.parser")
        
        fights = []
        
        # Get event date/time
        event_time = None
        time_el = soup.select_one("[class*='datetime'], time, [class*='time']")
        
        # Try to find date in page text
        date_pattern = re.search(r'(\w+ \d+,? \d{4})', r.text)
        
        # Get fight rows
        fight_rows = soup.select("li[class*='fightCard'], div[class*='fightCard'], tr[class*='fight']")
        
        if not fight_rows:
            # Try alternate selectors
            fight_rows = soup.select(".fightCardMatchup, [data-fight-id]")

        for i, row in enumerate(fight_rows):
            fighters = row.select("[class*='fighter'] span, [class*='name']")
            names = [f.get_text(strip=True) for f in fighters if f.get_text(strip=True)]
            
            if len(names) >= 2:
                fights.append({
                    "id": f"fight_{i}",
                    "position": i,
                    "fighter1": names[0],
                    "fighter2": names[1] if len(names) > 1 else "TBA",
                    "weight_class": "",
                    "is_main_event": i == 0,
                    "estimated_start": None,  # Set by scheduler
                    "actual_start": None,
                    "status": "scheduled"  # scheduled | live | finished
                })

        return fights
    except Exception as e:
        print(f"[Tapology] Error fetching fights for {event_url}: {e}")
        return []


def build_fight_schedule(card_start_utc: datetime, fights: list) -> list:
    """
    Estimate individual fight start times based on card start.
    Works backwards from main event position.
    Average fight: 15 mins. Walkouts + intros: 10 mins. Buffer: 5 mins.
    """
    AVG_FIGHT_DURATION = 20  # minutes (conservative)
    WALKOUT_TIME = 10  # minutes before each fight

    total = len(fights)
    scheduled = []

    for i, fight in enumerate(fights):
        # Position 0 = main event (last fight), so reverse
        position_from_start = total - 1 - i
        offset_mins = position_from_start * AVG_FIGHT_DURATION
        estimated = card_start_utc + timedelta(minutes=offset_mins)
        
        fight = fight.copy()
        fight["estimated_start"] = estimated.isoformat()
        fight["alarm_time"] = (estimated - timedelta(minutes=10)).isoformat()
        scheduled.append(fight)

    return scheduled


def save_schedule(events_data, path="schedule.json"):
    with open(path, "w") as f:
        json.dump(events_data, f, indent=2, default=str)
    print(f"[Tapology] Saved schedule to {path}")


def fetch_full_schedule():
    """Main function — fetch events and their fights"""
    print("[Tapology] Fetching upcoming events...")
    events = get_upcoming_events()
    
    full_data = []
    for event in events[:5]:  # Top 5 upcoming
        print(f"[Tapology] Fetching fights for: {event['name']}")
        fights = get_event_fights(event["url"])
        full_data.append({
            "name": event["name"],
            "url": event["url"],
            "fights": fights
        })
        time.sleep(1.5)  # Be polite

    save_schedule(full_data)
    return full_data


if __name__ == "__main__":
    fetch_full_schedule()
