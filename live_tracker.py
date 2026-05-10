import requests
from bs4 import BeautifulSoup
import re
import json
import time
from datetime import datetime

HEADERS = {
    "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15",
    "Accept-Language": "en-GB,en;q=0.9",
}

# Keywords that indicate a fight just ended
RESULT_KEYWORDS = [
    "wins by", "wins via", "decision", "tko", "ko", "knockout",
    "submission", "rear naked", "guillotine", "unanimous", "split",
    "majority", "disqualification", "no contest", "official result",
    "and the winner", "and still", "and new"
]

LIVE_BLOG_SOURCES = [
    "https://www.mmafighting.com/",
    "https://www.bloodyelbow.com/",
]


class LiveFightTracker:
    def __init__(self, event_name: str, fights: list, on_fight_ended_callback):
        """
        event_name: e.g. "UFC 314"
        fights: list of fight dicts from tapology scraper (ordered main event first)
        on_fight_ended_callback: function(fight) called when a fight ends
        """
        self.event_name = event_name
        self.fights = fights  # index 0 = main event
        self.current_fight_index = len(fights) - 1  # start from first fight
        self.completed_fights = set()
        self.on_fight_ended = on_fight_ended_callback
        self.running = False
        self.poll_interval = 90  # seconds


    def search_tapology_results(self):
        """Check Tapology live results page"""
        try:
            # Tapology fight center shows live results
            url = "https://www.tapology.com/fightcenter"
            r = requests.get(url, headers=HEADERS, timeout=10)
            soup = BeautifulSoup(r.text, "html.parser")
            text = soup.get_text().lower()
            return text
        except Exception as e:
            print(f"[Tracker] Tapology poll error: {e}")
            return ""


    def search_mmafighting_liveblog(self):
        """Check MMA Fighting for live results during the event"""
        try:
            r = requests.get("https://www.mmafighting.com/", headers=HEADERS, timeout=10)
            soup = BeautifulSoup(r.text, "html.parser")
            
            # Look for live blog links
            links = soup.select("a[href]")
            live_links = [
                l["href"] for l in links 
                if any(kw in l.get_text().lower() for kw in ["live", "results", "blog"])
                and self.event_name.lower().replace(" ", "-") in l["href"].lower()
            ]
            
            if not live_links:
                return ""
            
            r2 = requests.get(live_links[0], headers=HEADERS, timeout=10)
            return r2.text.lower()
        except Exception as e:
            print(f"[Tracker] MMA Fighting poll error: {e}")
            return ""


    def detect_fight_result(self, page_text: str, fight: dict) -> bool:
        """
        Check if a specific fight has ended based on page text.
        Looks for fighter names near result keywords.
        """
        f1 = fight["fighter1"].lower().split()[-1]  # Last name
        f2 = fight["fighter2"].lower().split()[-1]

        for keyword in RESULT_KEYWORDS:
            # Check if result keyword appears near either fighter's last name
            pattern = rf"({re.escape(f1)}|{re.escape(f2)}).{{0,80}}{re.escape(keyword)}"
            if re.search(pattern, page_text, re.IGNORECASE):
                return True
            pattern2 = rf"{re.escape(keyword)}.{{0,80}}({re.escape(f1)}|{re.escape(f2)})"
            if re.search(pattern2, page_text, re.IGNORECASE):
                return True

        return False


    def check_for_results(self):
        """Poll all sources and check for completed fights"""
        print(f"[Tracker] Polling live results... ({datetime.now().strftime('%H:%M:%S')})")
        
        # Get text from sources
        tapology_text = self.search_tapology_results()
        time.sleep(2)
        mma_text = self.search_mmafighting_liveblog()
        
        combined_text = tapology_text + " " + mma_text

        # Check each non-completed fight
        # Go from undercard upward
        for i in range(len(self.fights) - 1, -1, -1):
            fight = self.fights[i]
            fight_id = fight["id"]
            
            if fight_id in self.completed_fights:
                continue
                
            if self.detect_fight_result(combined_text, fight):
                print(f"[Tracker] ✅ FIGHT ENDED: {fight['fighter1']} vs {fight['fighter2']}")
                self.completed_fights.add(fight_id)
                fight["status"] = "finished"
                fight["actual_end"] = datetime.utcnow().isoformat()
                
                # Trigger callback — this fires the alarms for the NEXT fight
                self.on_fight_ended(fight, next_fight=self.fights[i-1] if i > 0 else None)


    def start(self):
        """Start the live polling loop"""
        self.running = True
        print(f"[Tracker] 🔴 LIVE TRACKING STARTED: {self.event_name}")
        print(f"[Tracker] Polling every {self.poll_interval}s")
        
        while self.running:
            self.check_for_results()
            
            # If all fights done, stop
            if len(self.completed_fights) >= len(self.fights):
                print(f"[Tracker] All fights completed. Stopping tracker.")
                self.running = False
                break
                
            time.sleep(self.poll_interval)


    def stop(self):
        self.running = False
        print(f"[Tracker] Tracker stopped.")


# Standalone test
if __name__ == "__main__":
    test_fights = [
        {"id": "f1", "fighter1": "Islam Makhachev", "fighter2": "Charles Oliveira", "position": 0},
        {"id": "f2", "fighter1": "Volkanovski", "fighter2": "Lopes", "position": 1},
    ]
    
    def on_ended(fight, next_fight):
        print(f"CALLBACK: {fight['fighter1']} fight ended. Next up: {next_fight}")
    
    tracker = LiveFightTracker("UFC 314", test_fights, on_ended)
    tracker.check_for_results()  # Single test poll
