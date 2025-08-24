import os
import datetime
import requests
from bs4 import BeautifulSoup
from flask import Flask, render_template, jsonify
from google.cloud import firestore

# Initialize Flask App and Firestore DB
# When running on Cloud Run, authentication is handled automatically.
app = Flask(__name__)
db = firestore.Client()


@app.route('/')
def index():
    """Serves the frontend HTML page."""
    return render_template('index.html')


@app.route('/scrape')
def scrape_and_trigger_email():
    """
    Scrapes the Old Forester website for new events. If new events are found,
    it writes a document to the 'mail' collection in Firestore, which
    triggers the "Trigger Email from Firestore" extension to send an email.
    """
    url = "https://www.oldforester.com/book-a-tour/"
    new_events_found = 0
    new_event_details = []  # Store details for the email body

    try:
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        }
        response = requests.get(url, headers=headers)
        response.raise_for_status()
        soup = BeautifulSoup(response.content, 'html.parser')
        event_items = soup.find_all('li', class_='item')

    except requests.exceptions.RequestException as e:
        print(f"Error fetching the URL: {e}")
        return jsonify({"message": f"Failed to fetch the webpage: {e}"}), 500

    # --- Process each event and check against Firestore ---
    for item in event_items:
        event_id = item.get('id')
        if not event_id:
            continue

        event_doc_ref = db.collection('old_forester_events').document(event_id)

        # If the event already exists in our database, skip it
        if event_doc_ref.get().exists:
            continue

        # --- If it's a new event, extract details and save it ---
        new_events_found += 1
        try:
            title = item.find('h2', class_='h5').get_text(strip=True)
            price = item.find('p', class_='price').get_text(strip=True)
            description = item.find_all('p')[1].get_text(strip=True)
            link = item.find('a', class_='btn')['href']

            # Add details to our list for the email
            new_event_details.append({'title': title, 'price': price, 'link': link})

            # Save the new event to the 'old_forester_events' collection
            event_doc_ref.set({
                'title': title,
                'price': price,
                'description': description,
                'link': link,
                'scrapedAt': datetime.datetime.now(datetime.timezone.utc)
            })

        except (AttributeError, IndexError) as e:
            print(f"Could not parse details for event ID {event_id}: {e}")
            continue

    # --- If new events were found, create an email document in Firestore ---
    if new_events_found > 0:
        subject = f"New Old Forester Event(s) Found! ({new_events_found})"

        # Build a nicely formatted HTML body for the email
        html_body = f"<h2>Found {new_events_found} new event(s) on the Old Forester website:</h2><ul>"
        for event in new_event_details:
            html_body += f"<li><strong>{event['title']}</strong> ({event['price']}) - <a href='{event['link']}'>Learn More</a></li>"
        html_body += "</ul>"

        # This write operation triggers the Firebase Extension to send the email
        db.collection('mail').add({
            "to": "awfasano@gmail.com",
            "message": {
                "subject": subject,
                "html": html_body,
            }
        })
        message = f"Scraping complete. Found and saved {new_events_found} new events. Notification triggered."
    else:
        message = "Scraping complete. No new events found."

    return jsonify({"message": message}), 200


if __name__ == "__main__":
    # The port is automatically set by Cloud Run.
    app.run(debug=True, host='0.0.0.0', port=int(os.environ.get('PORT', 8080)))
