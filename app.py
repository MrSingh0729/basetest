from flask import Flask, Blueprint, redirect, request, session, render_template_string
import requests
from models import db, User
from datetime import datetime
import config

# Initialize Flask app
app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///app.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.secret_key = config.SECRET_KEY

# Initialize database
db.init_app(app)
with app.app_context():
    db.create_all()

# Define blueprint routes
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

# Register blueprint
app.register_blueprint(auth_bp)

# Helper function to convert timestamp to mm/dd/yyyy
def format_date(timestamp_ms):
    if timestamp_ms is None:
        return ""
    from datetime import datetime
    dt = datetime.fromtimestamp(timestamp_ms / 1000)
    return dt.strftime("%m/%d/%Y")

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
        
        formatted_data = []
        for record in records:
            fields = record.get("fields", {})
            # Convert timestamp to mm/dd/yyyy
            if "Date" in fields:
                fields["Date"] = format_date(fields["Date"])
            formatted_data.append(fields)
        
        return render_template_string(HTML_TEMPLATE, data=formatted_data)
    
    except requests.exceptions.RequestException as e:
        return f"Error fetching Bitable data: {str(e)}", 500

@app.route("/add_data", methods=["GET", "POST"])
def add_data():
    if "access_token" not in session:
        return redirect("/login")
    
    if request.method == "POST":
        # Get form data
        date_str = request.form.get("date")
        model = request.form.get("model")
        fpy = request.form.get("fpy")
        good_qty = request.form.get("good_qty")
        input_qty = request.form.get("input")  # Renamed to avoid conflict with built-in function
        ndf_qty = request.form.get("ndf_qty")
        ndf_rate = request.form.get("ndf_rate")
        ng_qty = request.form.get("ng_qty")
        ng_rate = request.form.get("ng_rate")
        py = request.form.get("py")
        rty = request.form.get("rty")
        station = request.form.get("station")
        shift = request.form.get("shift")
        
        # Convert date string to Unix timestamp in milliseconds
        try:
            from datetime import datetime
            date_obj = datetime.strptime(date_str, "%Y-%m-%d")
            timestamp_ms = int(date_obj.timestamp() * 1000)
        except ValueError:
            return "Invalid date format. Use YYYY-MM-DD", 400
        
        # Prepare API request
        bitable_url = f"https://open.larksuite.com/open-apis/bitable/v1/apps/{config.BITABLE_APP_TOKEN}/tables/{config.BITABLE_TABLE_ID}/records"
        headers = {
            "Authorization": f"Bearer {session['access_token']}",
            "Content-Type": "application/json"
        }
        
        # Convert numeric fields to integers, handle empty values
        def to_int(value):
            return int(value) if value else 0
        
        payload = {
            "fields": {
                "Date": timestamp_ms,
                "MODEL": model,
                "FPY": fpy,
                "RTY": rty,
                "Good_QTY": to_int(good_qty),
                "Input": to_int(input_qty),
                "NDF_QTY": to_int(ndf_qty),
                "NDF_Rate": ndf_rate,
                "NG_QTY": to_int(ng_qty),
                "NG_Rate": ng_rate,
                "PY": py,
                "Shift": shift,
                "Station": station
            }
        }
        
        try:
            response = requests.post(bitable_url, headers=headers, json=payload)
            response.raise_for_status()
            
            # Check response
            response_data = response.json()
            if response_data.get("code") == 0:
                return redirect("/bitable")
            else:
                error_msg = response_data.get("msg", "Unknown error")
                return f"Error adding data: {error_msg}", 500
            
        except requests.exceptions.RequestException as e:
            return f"Error adding data: {str(e)}", 500
    
    return render_template_string(ADD_DATA_TEMPLATE)

# HTML templates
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
        .add-btn { background: #28a745; color: white; padding: 10px 20px; text-decoration: none; border-radius: 4px; font-weight: 500; margin-bottom: 1.5em; }
        .add-btn:hover { background: #218838; }
        .date-cell { font-family: monospace; }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>Factory Data Dashboard</h1>
            <div>
                <a href="/add_data" class="add-btn">Add New Data</a>
                <a href="/logout" class="logout-btn">Logout</a>
            </div>
        </div>
        
        {% if data and data|length > 0 %}
            <h2>Bitable Records (Date format: MM/DD/YYYY)</h2>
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
                        {% for key, value in row.items() %}
                            <td{% if key == 'Date' %} class="date-cell"{% endif %}>{{ value or '' }}</td>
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

ADD_DATA_TEMPLATE = """
<!DOCTYPE html>
<html>

<head>
    <title>Add Factory Data</title>
    <style>
        body {
            font-family: Arial, sans-serif;
            margin: 2em;
            background-color: #f5f5f5;
        }

        .container {
            max-width: 600px;
            margin: auto;
            background: white;
            padding: 2em;
            border-radius: 8px;
            box-shadow: 0 2px 10px rgba(0, 0, 0, 0.1);
        }

        h1 {
            color: #333;
            margin-bottom: 1.5em;
        }

        .form-group {
            margin-bottom: 1.5em;
        }

        label {
            display: block;
            margin-bottom: 0.5em;
            font-weight: 600;
            color: #495057;
        }

        input[type="text"],
        input[type="date"],
        input[type="number"] {
            width: 100%;
            padding: 10px;
            border: 1px solid #ddd;
            border-radius: 4px;
        }

        button {
            background: #28a745;
            color: white;
            padding: 10px 20px;
            border: none;
            border-radius: 4px;
            font-weight: 500;
            cursor: pointer;
        }

        button:hover {
            background: #218838;
        }

        .back-link {
            display: inline-block;
            margin-top: 1.5em;
            color: #007bff;
            text-decoration: none;
        }

        .back-link:hover {
            text-decoration: underline;
        }

        .note {
            font-size: 0.9em;
            color: #6c757d;
            margin-top: 0.5em;
        }

        .date-input {
            position: relative;
        }

        .date-input input[type="date"] {
            padding-right: 30px;
        }

        .date-input::after {
            content: "📅";
            position: absolute;
            right: 10px;
            top: 50%;
            transform: translateY(-50%);
            pointer-events: none;
        }
    </style>
</head>

<body>
    <div class="container">
        <h1>Add New Factory Data</h1>

        <form method="POST">
            <div class="form-group">
                <label for="date">Date:</label>
                <div class="date-input">
                    <input type="date" id="date" name="date" required>
                </div>
                <div class="note">Select date using the calendar (YYYY-MM-DD format)</div>
            </div>
            <div class="form-group">
                <label for="model">Model:</label>
                <input type="text" id="model" name="model" required>
            </div>
            <div class="form-group">
                <label for="fpy">FPY (%):</label>
                <input type="text" id="fpy" name="fpy" required placeholder="e.g., 99.5">
            </div>
            <div class="form-group">
                <label for="py">PY (%):</label>
                <input type="text" id="py" name="py" required placeholder="e.g., 99.5">
            </div>
            <div class="form-group">
                <label for="rty">RTY (%):</label>
                <input type="text" id="rty" name="rty" required placeholder="e.g., 99.5">
            </div>
            <div class="form-group">
                <label for="ng_qty">NG_QTY:</label>
                <input type="number" id="ng_qty" name="ng_qty" required min="0">
            </div>
            <div class="form-group">
                <label for="ng_rate">NG_RATE (%):</label>
                <input type="text" id="ng_rate" name="ng_rate" required placeholder="e.g., 0.5">
            </div>
            <div class="form-group">
                <label for="ndf_qty">NDF_QTY:</label>
                <input type="number" id="ndf_qty" name="ndf_qty" required min="0">
            </div>
            <div class="form-group">
                <label for="ndf_rate">NDF_RATE (%):</label>
                <input type="text" id="ndf_rate" name="ndf_rate" required placeholder="e.g., 0.5">
            </div>
            <div class="form-group">
                <label for="shift">Shift:</label>
                <input type="text" id="shift" name="shift" required>
            </div>
            <div class="form-group">
                <label for="station">Station:</label>
                <input type="text" id="station" name="station" required>
            </div>
            <div class="form-group">
                <label for="input">Input:</label>
                <input type="number" id="input" name="input" required min="0">
            </div>
            <div class="form-group">
                <label for="good_qty">GOOD_QTY:</label>
                <input type="text" id="good_qty" name="good_qty" required>
            </div>

            <button type="submit">Add Data</button>
        </form>

        <a href="/bitable" class="back-link">Back to Dashboard</a>
    </div>

    <script>
        // Set today's date as default
        document.getElementById('date').valueAsDate = new Date();

        // Format date display to MM/DD/YYYY
        document.getElementById('date').addEventListener('change', function (e) {
            const date = new Date(e.target.value);
            const formattedDate = date.toLocaleDateString('en-US');
            console.log('Selected date:', formattedDate);
        });
    </script>
</body>

</html>
"""

if __name__ == "__main__":
    app.run(debug=True)