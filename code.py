# This is v1.1 of my MNetwork Bot Framework - Copy the code and enter your values where it says "ENTER".

from __future__ import annotations
import requests
import colorama
from colorama import Fore, Back, Style
import time
from datetime import datetime, timedelta
import re
import os


def fetch_response(prompt: str) -> str:
    # Your code here. Make sure to use a return block and return a string.

API_BASE = "https://api.maltion.com"
STORAGE = "last-notifs.txt"

def load_last_id() -> int | None:
    if not os.path.exists(STORAGE):
        return None
    try:
        return int(open(STORAGE, "r", encoding="utf-8").read().strip())
    except Exception:
        return None

def save_last_id(nid: int) -> None:
    with open(STORAGE, "w", encoding="utf-8") as f:
        f.write(str(nid))

colorama.init(autoreset=True)

def login(username: str, password: str) -> requests.Session:
    print(Fore.RED + "/!\\ WARNING /!\\\nWhen sharing your code online, make sure not to include your credentials in this function! You can either load it from a file, or have it be an environment variable.")
    s = requests.Session()
    s.headers.update({
        "Accept": "application/json",
        "Origin": "https://network.maltion.com",
        "Referer": "https://network.maltion.com/",
        "User-Agent": "Mozilla/5.0",
    })

    r = s.post(f"{API_BASE}/login", json={"username": username, "password": password}, timeout=20)

    r.raise_for_status()
    return Session(s, username)

def parse_iso(ts: str) -> datetime:
    return datetime.fromisoformat(ts)

def notif_actor_name(notif_content: str) -> str | None:
    m = re.search(r"^@\((.*?)\)\s+mentioned you", notif_content)
    return m.group(1) if m else None

class Session():
    def __init__(self, session, username):
        self.username = username
        self.session = session
    def find_post_for_notification(
        self,
        notif: "Notification",
        bot_username: str,
        window_seconds: int = 180,   # ±3* minutes
        max_pages: int = 15,         # safety cap
    ) -> "ThreadPost | None":
        actor = notif_actor_name(notif.content)
        target = parse_iso(notif.timestamp)
        low = target - timedelta(seconds=window_seconds)
        high = target + timedelta(seconds=window_seconds)

        best_post = None
        best_diff = None

        for page in range(1, max_pages + 1):
            posts = self.get_thread_posts(thread_id=notif.thread_id, page=page, sort="DESC")
            if not posts:
                break

            # posts are newest->oldest; last item is oldest on the page
            try:
                oldest_on_page = parse_iso(posts[-1].timestamp)
            except Exception:
                oldest_on_page = None

            for p in posts:
                # must mention the bot
                if f"@{bot_username}".lower() not in p.content.lower():
                    continue

                # if we can, match the actor (person who mentioned you)
                if actor and p.author_name.lower() != actor.lower():
                    continue

                try:
                    pt = parse_iso(p.timestamp)
                except Exception:
                    continue

                if not (low <= pt <= high):
                    continue

                diff = abs((pt - target).total_seconds())
                if best_diff is None or diff < best_diff:
                    best_diff = diff
                    best_post = p

            # early stop: once we're past the time window, older pages won't help
            if oldest_on_page and oldest_on_page < low:
                break

        return best_post
    def notif_count(self):
        """Returns notifications count as an integer."""
        n = self.session.get(f"{API_BASE}/notifications-preview")
        return n.json()["notifications"]
    def get_notifs(self):
        """Returns a list of notifications as Notification objects"""
        n = self.session.get(f"{API_BASE}/notifications")
        json = n.json()
        list = json["notifications"]
        notifications = []
        for notif in list:
            id = notif["id"]
            recipient_id = notif["user_id"]
            type = notif["type"]
            content = notif["content"]
            thread_id = notif["reference_id"]
            msg_type = notif["reference_type"]
            timestamp = notif["timestamp"]
            is_read = True if notif["is_read"] == 1 else False
            this_obj = Notification(id, recipient_id, type, content, thread_id, timestamp, is_read, msg_type)
            notifications.append(this_obj)
        return notifications
    def get_thread_posts(self, thread_id, page, sort):
        """Returns a list of ThreadPost objects"""
        thread = self.session.get(f"{API_BASE}/mnetwork/get-thread-posts?thread={thread_id}&sort={sort}&page={page}")
        posts = thread.json()["posts"]
        thread_posts = []
        for post in posts:
            id = post["id"]
            thread_id = post["thread_id"]
            auth_id = post["author_id"]
            auth_name = post["author_name"]
            content = post["content"]
            timestamp = post["timestamp"]
            likes = post["likes"]
            has_image = True if post["has_image"] == "1" else False
            parent_post_id = post["parent_post_id"]
            liked = post["liked"]

            post_obj = ThreadPost(
                id = id,
                thread_id = thread_id,
                author_id = auth_id,
                author_name = auth_name,
                content = content,
                timestamp = timestamp,
                likes = likes,
                has_image = has_image,
                parent_post_id = parent_post_id,
                liked = liked
            )

            thread_posts.append(post_obj)
        return thread_posts
    def create_post(self, thread_id: int, content: str, parent_post_id: int = 0):
        url = f"{API_BASE}/mnetwork/create-post"
        data = {
            "thread_id": str(thread_id),
            "content": content,
            "parent_post_id": str(parent_post_id),
        }
        r = self.session.post(url, data=data, timeout=60)

        if r.status_code >= 400:
            print(Fore.RED + f"Failed to create post: {r.status_code} {r.text[:500]}")
            r.raise_for_status()

        try:
            return r.json()
        except ValueError:
            return r.text
    def find_posts(self, thread_id, username):
        pings = []
        for page in range(30):
            posts = self.get_thread_posts(thread_id=thread_id, page=1 + page, sort="DESC")
            if len(posts) < 1:
                return pings
            for post in posts:
                if post.content[:len(username) + 1] == f"@{username}":
                    pings.append(post)
        return pings

class ThreadPost():
    def __init__(self, id, thread_id, author_id, author_name, content, timestamp, likes, has_image, parent_post_id, liked):
        self.id = id
        self.thread_id = thread_id
        self.author_id = author_id
        self.author_name = author_name
        self.content = content
        self.timestamp = timestamp
        self.likes = likes
        self.has_image = has_image
        self.parent_post_id = parent_post_id
        self.liked = True if liked == "true" else False
    def reply(self, session: "Session", content: str):
        # If this post is a reply, reply under its top-level parent
        parent = self.parent_post_id if int(self.parent_post_id) != 0 else self.id
        return session.create_post(
            thread_id=self.thread_id,
            content=content,
            parent_post_id=parent
        )



class Notification():
    def __init__(self, id, recipient_id, type, content, thread_id, timestamp, is_read, notif_type):
        self.id = id
        self.recipient_id = recipient_id
        self.location = type
        self.content = content
        self.thread_id = thread_id
        self.timestamp = timestamp
        self.is_read = is_read
        self.notif_type = notif_type

session = login(username="ENTER", password="ENTER") # Enter credentials. You can either enter them here or use an #environment variable.
print(f"Logged in to {session.username}\n")

print(f"{Back.WHITE + "*"} {Back.BLUE + " MNetwork Bot Framework V1.1 "}")
print(f"{Back.WHITE + "*"} {Back.BLUE + " Coded by @directprogrammer1 (GITHUB) "}")



def check_pings():
    global user
    if session.notif_count() <= 0:
        return


    notifications = session.get_notifs()
    mentions = [n for n in notifications if n.notif_type == "post_mention"]
    mentions.sort(key=lambda n: n.timestamp, reverse=True)

    if not mentions:
        return

    notif = mentions[0]

    last_id = load_last_id()
    print(f"DEBUG: newest notif id={notif.id}, last_id={last_id}, thread={notif.thread_id}, content={notif.content}")
    if last_id is not None and notif.id == last_id:
        print("Most recent mention already handled.")
        return

    post = session.find_post_for_notification(notif, bot_username=session.username)

    prompt = post.content if post else notif.content
    reply = f"@{post.author_name} {fetch_response(prompt)}"
    user = post.author_name

    # Only mark handled after a successful post
    result = post.reply(session, reply) if post else session.create_post(...)
    print("Posted:", result)

    save_last_id(notif.id)

global resp_str
resp_str = ''

while True: # ok
    global error
    global user
    user = None
    os.system('cls' if os.name == 'nt' else 'clear')
    resp_str = None
    print(Fore.GREEN + "\nChecking for pings...\n")
    try:
        check_pings()
        if resp_str and user:
            print(Fore.BLUE + f"{user} pinged the bot, responding with {resp_str}")
        error = None
    except Exception as e:
        error = e
        print(Fore.RED + "Error:", repr(e))
    time.sleep(5)
    for i in range(10):
        os.system('cls' if os.name == 'nt' else 'clear')

        print(Fore.YELLOW + f"Logged in to {session.username}\n")

        print(f"{Back.WHITE + "*"} {Back.BLUE + " MNetwork Bot Framework V1.1 "}")
        print(f"{Back.WHITE + "*"} {Back.BLUE + " Coded by @directprogrammer1 (GITHUB) "}")

        if session.notif_count() > 0 and resp_str and user:
            print(Fore.BLUE + f"User {user} pinged, responding with {resp_str}")
        print("..." if session.notif_count() > 0 else "No notifications...")

        print(Fore.CYAN + f"\n{10 - i} seconds until next check...")
        if error:
            print(Fore.RED + "Error:", repr(error))
        time.sleep(1)

# Feel free to use with credit.
