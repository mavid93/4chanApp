
import requests

BOARD_URL = "https://a.4cdn.org/v/catalog.json"


def fetch_thread_names():
    try:
        response = requests.get(BOARD_URL, timeout=15)
        response.raise_for_status()

        pages = response.json()
        threads = []

        for page in pages:
            for thread in page["threads"]:
                title = thread.get("sub", "").strip()

                # Use comment text if the thread has no subject
                if not title:
                    title = thread.get("com", "No title")

                # Remove HTML tags
                from bs4 import BeautifulSoup
                title = BeautifulSoup(title, "html.parser").get_text(" ", strip=True)

                threads.append(title)

        return threads

    except requests.RequestException as error:
        print(f"API request failed: {error}")
        return []


if __name__ == "__main__":
    thread_names = fetch_thread_names()

    print(f"\nFound {len(thread_names)} threads on /v/\n")
    print("=" * 70)

    for index, name in enumerate(thread_names, start=1):
        print(f"{index}. {name}")
