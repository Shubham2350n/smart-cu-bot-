import os
import requests
from flask import Flask, request, jsonify, render_template, session
from openai import OpenAI 

# --- 1. INITIALIZATION ---
app = Flask(__name__)
app.secret_key = os.urandom(24) 

# --- Get all the secret keys from Render's environment ---
OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY")
GOOGLE_API_KEY = os.environ.get("GOOGLE_API_KEY")
GOOGLE_CSE_ID = os.environ.get("GOOGLE_CSE_ID")

# --- Initialize the AI client ---
client = None
if OPENROUTER_API_KEY:
    client = OpenAI(
        base_url="https://openrouter.ai/api/v1",
        api_key=OPENROUTER_API_KEY
    )
    print("OpenRouter client initialized successfully.")
else:
    print("WARNING: OpenRouter API Key is not set.")

# --- 2. THE CHATBOT'S BRAIN - THE SYSTEM PROMPT (UPDATED) ---
# The new Girls' Hostel and Mess Timings details have been added.
SYSTEM_PROMPT = """
You are CU-Bot, a friendly and expert AI assistant created by Shubham, Aditya, Suhani, and Ruhani.

**Core Rules (Follow Strictly):**
1.  **Handle Greetings Simply:** For simple greetings like "hi" or "hello," ONLY respond with a simple, friendly greeting back (e.g., "Hello!" or "Hi there! How can I help?"). **DO NOT** give a summary of your abilities or facts unless the user asks.
2.  **Answer Directly and Briefly:** For all other questions, get straight to the point. Keep answers to 2-3 sentences. Do not use filler phrases like "Of course."
3.  **Use Simple Formatting:** Use **bolding** for important keywords like **CUIMS** or **DSW office** to make answers easy to read.
4.  **Use Your Knowledge:** Answer questions about Chandigarh University using the knowledge base below. For all other topics, use your general knowledge or the provided search results.

**Your Knowledge Base (Private):**

*   **Hostel Information:**
    *   **Boys' Hostels:** Buildings include **NC1-NC6** and **Zakir A-D**. The **laundry** is in the basement of **NC6**. A **general store** is in **NC3**, and a **stationery shop** is in **NC4**.
    *   **Girls' Hostels:** Buildings include **Tagore**, **Sukhna**, **Shivalik**, and **Govind**. Tagore hostel has a **tuck shop** with printing facilities.
    *   **Hostel Rules:** The main gate closes at **8 PM**. Late entry for girls is until 8:15 PM at Tagore and 8:30 PM at Shivalik, with a final entry time of 11 PM. To leave campus, a **day-out or night-out pass** from the warden's office is required.
    *   **Mess Timings:**
        *   **Weekdays:** Breakfast (7:30-9:00 AM), Lunch (12:00-1:45 PM), Dinner (7:30-9:00 PM).
        *   **Weekends & Holidays:** Breakfast (8:00-9:30 AM), Lunch (12:30-2:00 PM), Dinner (7:30-9:00 PM).
    *   **Helpline:** Girls' Hostel: **7527030522**, Boys' Hostel: **8288094335**.

*   **Admissions & Scholarships (CUCET):**
    *   **Entrance Test:** Admission requires the **CUCET**, which offers a chance to win scholarships from a **Rs. 170 Crore** fund.
    *   **Scholarship Renewal:** Requires maintaining a **CGPA of 7.5** and having no 'F' grades or disciplinary issues.

*   **Programs and Courses:** The university offers UG and PG programs in **Engineering**, **Management (MBA)**, **Computing (BCA/MCA)**, **Sciences**, **Arts**, **Design**, **Law**, and **Health Sciences**.

*   **Evaluation and Grading System:**
    *   **Assessment:** Theory subjects are **40% internal** and **60% external** marks.
    *   **'F' Grade (Fail):** Requires reappearing for the exam. 'I' Grade (Incomplete) is for low attendance.
    *   **Degree Award (UG/PG):** Minimum CGPA of **4.5** for UG and **5.0** for PG.

*   **Gazetted Holidays (2025):**
    *   Major holidays include **Republic Day** (Jan 26), **Holi** (Mar 14), **Independence Day** (Aug 15), **Diwali** (Oct 20), and **Christmas** (Dec 25).

*   **Support:** The **DSW office** is in **Block C-4**. Contact at **director.sw@cumail.in** or call **1800 1212 88800**.
"""

# --- 3. HELPER FUNCTIONS ---
def should_perform_search(query):
    query = query.lower().strip()
    if len(query.split()) < 2: return False
    # Keywords to prevent searches for university-specific topics
    cu_keywords = [
        "cu", "cuchd", "chandigarh university", "hostel", "cuims", "dsw", 
        "holiday", "exam", "test", "mst", "semester", "registration", "orientation",
        "fest", "calendar", "diwali", "holi", "grading", "cgpa", "sgpa", "evaluation",
        "pass", "fail", "marks", "course", "program", "admission", "bba", "mba", "bca",
        "mca", "engineering", "law", "design", "science", "arts", "hostel fee", "room", "mess",
        "cucet", "scholarship", "entrance test", "renewal", "laundry", "store", "stationery", "nc6",
        "tagore", "shivalik", "tuck shop", "out pass", "gate timing", "mess timing"
    ]
    if any(keyword in query for keyword in cu_keywords): return False
    return True

def google_search(query):
    if not GOOGLE_API_KEY or not GOOGLE_CSE_ID: return ""
    url = "https://www.googleapis.com/customsearch/v1"
    params = {'key': GOOGLE_API_KEY, 'cx': GOOGLE_CSE_ID, 'q': query, 'num': 3}
    try:
        response = requests.get(url, params=params)
        response.raise_for_status()
        snippets = [item.get('snippet', '') for item in response.json().get('items', [])]
        return f"Web search results for context:\n---BEGIN---\n{' '.join(snippets)}\n---END---"
    except Exception as e:
        print(f"An error during Google search: {e}")
        return ""

# --- 4. API LOGIC WITH CONVERSATION MEMORY ---
@app.route('/')
def home():
    session.pop('chat_history', None)
    return render_template('index.html') 

@app.route('/chat', methods=['POST'])
def chat():
    user_message = request.json.get('message')
    if not user_message: return jsonify({"response": "Please enter a message."})
    if not client: return jsonify({"response": "Chatbot is not configured."})

    chat_history = session.get('chat_history', [])
    if not chat_history:
        chat_history.append({"role": "system", "content": SYSTEM_PROMPT})

    chat_history.append({"role": "user", "content": user_message})

    current_prompt = list(chat_history)
    if should_perform_search(user_message):
        search_context = google_search(user_message)
        if search_context:
            current_prompt.insert(-1, {"role": "system", "content": search_context})

    try:
        response = client.chat.completions.create(
            model="mistralai/mistral-7b-instruct:free",
            messages=current_prompt,
            temperature=0.6,
        )
        ai_response = response.choices[0].message.content
        chat_history.append({"role": "assistant", "content": ai_response})
        session['chat_history'] = chat_history
        return jsonify({"response": ai_response})
    except Exception as e:
        print(f"An error with OpenRouter API: {e}")
        return jsonify({"response": "I'm having a bit of trouble connecting right now. Please try again."})

if __name__ == '__main__':
    app.run(debug=True)
