from flask import Flask, request, jsonify
from models import Ticket, PRIORITY_CHOICES, tickets


app = Flask(__name__)

@app.route("/create", methods=["POST"])
def create_ticket():
    data = request.get_json(silent=True) or {}
    title = data.get("title", "")
    priority = data.get("priority")

    if not title or not isinstance(title, str) or len(title) < 3 or len(title) > 100:
        return jsonify({"error": "Title is required and must be between 3 and 100 characters"}), 400

    if priority not in PRIORITY_CHOICES:
        return jsonify({"error": "Invalid priority. Must be one of: " + ", ".join(PRIORITY_CHOICES)}), 400

    ticket = Ticket(title = title, priority = priority, description = data.get("description"), assignee = data.get("assignee"))

    tickets[ticket.id] = ticket

    return jsonify({"message": "Ticket created successfully", "ticket": ticket.to_dict()}), 201

@app.route("/get/<ticket_id>", methods=["GET"])
def get_ticket(ticket_id):
    ticket = tickets.get(ticket_id)
    if not ticket:
        return jsonify({"error": "Ticket not found"}), 404
    return jsonify({"ticket": ticket.to_dict()}), 200

@app.get('/tickets')
def getall_tickets():
    return jsonify({"tickets": list(tickets.values())}), 200

@app.patch('tickets/<ticket_id>')
def update_tickets(ticket_id):
    data = request.get_json(silent=true) or {}
    ticket = tickets.get(ticket_id)
    if not ticket:
        return jsonify({"error":"ticket details not found"})
if __name__ == "__main__":
    app.run(debug=True)