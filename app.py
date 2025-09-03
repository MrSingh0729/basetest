from flask import Flask, Blueprint, redirect, request, session, render_template_string
import requests
from models import db, User
from datetime import datetime
import config

# Initialize Flask app first
app = Flask(__name__)

# Configure database
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///app.db'  # Use SQLite for development
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.secret_key = config.SECRET_KEY  # Add this to config.py

# Initialize database
db.init_app(app)
with app.app_context():
    db.create_all()

# Define blueprint routes first
auth_bp = Blueprint("auth", __name__)

@auth_bp.route("/login")
def login():
    auth_url = f"https://open.larksuite.com/open-apis/authen/v1/index?app_id={config.APP_ID}&redirect_uri={config.REDIRECT_URI}&state=bitable"
    return redirect(auth_url)

@auth_bp.route("/callback")
def callback():
    code = request.args.get("code")
    payload = {
        "grant_type": "authorization_code",
        "code": code,
        "app_id": config.APP_ID,
        "app_secret": config.APP_SECRET
    }
    headers = {"Content-Type": "application/json"}
    resp = requests.post("https://open.larksuite.com/open-apis/authen/v1/access_token", 
                         headers=headers, json=payload)
    data = resp.json().get("data", {})
    
    if "error" in resp.json():
        return f"Authentication failed: {resp.json().get('error')}", 400
    
    session["access_token"] = data.get("access_token")
    session["open_id"] = data.get("open_id")

    user = User.query.get(data.get("open_id"))
    if not user:
        user = User(id=data.get("open_id"), name="Factory Analyst")
        db.session.add(user)
    user.last_login = datetime.utcnow()
    db.session.commit()

    return redirect("/bitable")

@auth_bp.route("/logout")
def logout():
    session.clear()
    return redirect("/")

# Register blueprint AFTER defining all routes
app.register_blueprint(auth_bp)

# Main app routes
@app.route("/")
def home():
    if "access_token" not in session:
        return redirect("/login")
    return redirect("/bitable")

@app.route("/bitable")
def show_bitable():
    if "access_token" not in session:
        return redirect("/login")
    
    access_token = session["access_token"]
    bitable_url = f"https://open.larksuite.com/open-apis/bitable/v1/apps/{config.BITABLE_APP_TOKEN}/tables/{config.BITABLE_TABLE_ID}/records"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json"
    }
    
    try:
        response = requests.get(bitable_url, headers=headers)
        response.raise_for_status()
        records = response.json().get("data", {}).get("items", [])
        
        # Define system fields to exclude
        system_fields = ["Record ID", "Created At", "SourceID"]
        
        formatted_data = []
        for record in records:
            fields = record.get("fields", {})
            # Filter out system fields
            filtered_fields = {k: v for k, v in fields.items() if k not in system_fields}
            formatted_data.append(filtered_fields)
        
        return render_template_string(HTML_TEMPLATE, data=formatted_data)
    
    except requests.exceptions.RequestException as e:
        return f"Error fetching Bitable data: {str(e)}", 500

# HTML template
HTML_TEMPLATE = """
<!DOCTYPE html>
<html>
<head>
    <title>Factory Data Dashboard</title>
    <style>
        body { font-family: Arial, sans-serif; margin: 2em; background-color: #f5f5f5; }
        .container { max-width: 1200px; margin: auto; background: white; padding: 2em; border-radius: 8px; box-shadow: 0 2px 10px rgba(0,0,0,0.1); }
        .header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 2em; border-bottom: 1px solid #eee; padding-bottom: 1em; }
        h1 { color: #333; margin: 0; }
        table { border-collapse: collapse; width: 100%; margin-top: 1em; }
        th, td { border: 1px solid #ddd; padding: 12px; text-align: left; }
        th { background-color: #f8f9fa; font-weight: 600; color: #495057; }
        tr:nth-child(even) { background-color: #f8f9fa; }
        tr:hover { background-color: #e9ecef; }
        .logout-btn { background: #dc3545; color: white; padding: 10px 20px; text-decoration: none; border-radius: 4px; font-weight: 500; transition: background 0.3s; }
        .logout-btn:hover { background: #c82333; }
        .no-data { text-align: center; padding: 2em; color: #6c757d; font-size: 1.2em; }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>Factory Data Dashboard</h1>
            <a href="/logout" class="logout-btn">Logout</a>
        </div>
        
        {% if data %}
            <h2>Bitable Records</h2>
            <table>
                <thead>
                    <tr>
                        {% for key in data[0].keys() %}
                            <th>{{ key }}</th>
                        {% endfor %}
                    </tr>
                </thead>
                <tbody>
                    {% for row in data %}
                    <tr>
                        {% for value in row.values() %}
                            <td>{{ value or '' }}</td>
                        {% endfor %}
                    </tr>
                    {% endfor %}
                </tbody>
            </table>
        {% else %}
            <div class="no-data">No data found in Bitable</div>
        {% endif %}
    </div>
</body>
</html>
"""

if __name__ == "__main__":
    app.run(debug=True)