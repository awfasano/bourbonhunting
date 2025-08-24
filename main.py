import os
import datetime
import requests
from bs4 import BeautifulSoup
from flask import Flask, render_template, jsonify
from google.cloud import firestore

# Initialize Flask App and Firestore DB
app = Flask(__name__)
db = firestore.Client()


@app.route('/')
def index():
    """Serves the frontend HTML page."""
    return render_template('index.html')


@app.route('/scrape')
def scrape_and_save_events():
    """
    API endpoint to trigger the scraping process.
    Scrapes the Old Forester website and saves new events to Firestore.
    """
    url = "https://www.oldforester.com/book-a-tour/"
    new_events_found = 0

    try:
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        }
        response = requests.get(url, headers=headers)
        response.raise_for_status()
        soup = BeautifulSoup(response.content, 'html.parser')
        event_items = soup.find_all('li', class_='item')

        if not event_items:
            return jsonify({"message": "No event items found on the page."}), 200

    except requests.exceptions.RequestException as e:
        print(f"Error fetching the URL: {e}")
        return jsonify({"message": f"Failed to fetch the webpage: {e}"}), 500

    for item in event_items:
        event_id = item.get('id')
        if not event_id:
            continue

        doc_ref = db.collection('old_forester_events').document(event_id)

        if doc_ref.get().exists:
            continue

        new_events_found += 1
        try:
            title = item.find('h2', class_='h5').get_text(strip=True)
            price = item.find('p', class_='price').get_text(strip=True)
            description = item.find_all('p')[1].get_text(strip=True)
            link = item.find('a', class_='btn')['href']

            event_data = {
                'title': title,
                'price': price,
                'description': description,
                'link': link,
                'scrapedAt': datetime.datetime.now(datetime.timezone.utc)
            }
            doc_ref.set(event_data)
        except (AttributeError, IndexError) as e:
            print(f"Could not parse details for event ID {event_id}: {e}")
            continue

    message = f"Scraping complete. Added {new_events_found} new events."
    return jsonify({"message": message}), 200


if __name__ == "__main__":
    app.run(debug=True, host='0.0.0.0', port=int(os.environ.get('PORT', 8080)))