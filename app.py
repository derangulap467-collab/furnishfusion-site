import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

from flask import Flask, jsonify, request, send_file

app = Flask(__name__)

_memory_state = {}
_dynamodb = None
_table = None

AWS_REGION = os.getenv("AWS_REGION", "ap-south-1")
STATE_TABLE = os.getenv("DYNAMODB_TABLE", "furnishfusion-state")


def get_table():
    global _dynamodb, _table
    if _table is not None:
        return _table
    try:
        import boto3

        _dynamodb = boto3.resource("dynamodb", region_name=AWS_REGION)
        _table = _dynamodb.Table(STATE_TABLE)
        _table.load()
        return _table
    except Exception:
        _table = None
        return None


@app.get("/")
def index():
    return send_file(Path(__file__).with_name("index.html"))


@app.get("/api/health")
def health():
    return jsonify({
        "status": "ok",
        "service": "FurnishFusion",
        "database": "dynamodb" if get_table() is not None else "in-memory",
        "region": AWS_REGION,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })


@app.get("/api/state/<session_id>")
def get_state(session_id):
    table = get_table()
    if table is not None:
        try:
            result = table.get_item(Key={"pk": f"state#{session_id}", "sk": "current"})
            return jsonify(result.get("Item", {}).get("state", {}))
        except Exception:
            pass
    return jsonify(_memory_state.get(session_id, {}))


@app.put("/api/state/<session_id>")
def put_state(session_id):
    state = request.get_json(silent=True) or {}
    table = get_table()
    if table is not None:
        try:
            table.put_item(Item={
                "pk": f"state#{session_id}",
                "sk": "current",
                "state": state,
                "updatedAt": datetime.now(timezone.utc).isoformat(),
            })
            return jsonify({"saved": True, "storage": "dynamodb"})
        except Exception:
            pass
    _memory_state[session_id] = state
    return jsonify({"saved": True, "storage": "in-memory"})


@app.post("/api/orders")
def create_order():
    body = request.get_json(silent=True) or {}
    order_id = "FF-" + uuid.uuid4().hex[:10].upper()
    order = {
        "id": order_id,
        "items": body.get("items", []),
        "total": body.get("total", 0),
        "customer": body.get("customer", {}),
        "createdAt": datetime.now(timezone.utc).isoformat(),
        "status": "confirmed",
    }

    table = get_table()
    if table is not None:
        try:
            table.put_item(Item={
                "pk": f"order#{order_id}",
                "sk": "current",
                "order": order,
                "createdAt": order["createdAt"],
            })
            return jsonify(order), 201
        except Exception:
            pass

    _memory_state[f"order#{order_id}"] = order
    return jsonify(order), 201


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")), debug=False)
