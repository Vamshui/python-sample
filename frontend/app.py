import os
from datetime import date, timedelta

import requests
from flask import Flask, flash, redirect, render_template, request, url_for

API_URL = os.environ.get("API_URL", "http://api:8000").rstrip("/")

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-change-me")


def api(method: str, path: str, **kwargs):
    return requests.request(method, f"{API_URL}{path}", timeout=10, **kwargs)


def error_message(resp: requests.Response) -> str:
    try:
        detail = resp.json().get("detail")
    except ValueError:
        return "Unexpected error from booking service"
    if isinstance(detail, list):
        return "; ".join(d.get("msg", "Invalid input") for d in detail)
    return str(detail)


@app.context_processor
def inject_globals():
    return {"today": date.today().isoformat()}


@app.route("/")
def index():
    today = date.today()
    check_in = request.args.get("check_in") or ""
    check_out = request.args.get("check_out") or ""
    guests = request.args.get("guests", "1")

    params = {"guests": guests}
    if check_in and check_out:
        params.update(check_in=check_in, check_out=check_out)

    try:
        resp = api("GET", "/rooms", params=params)
    except requests.RequestException:
        flash("Booking service is unavailable. Please try again shortly.", "error")
        return render_template("index.html", rooms=[], form=request.args)

    if resp.status_code != 200:
        flash(error_message(resp), "error")
        return render_template("index.html", rooms=[], form=request.args)

    form = {
        "check_in": check_in or today.isoformat(),
        "check_out": check_out or (today + timedelta(days=1)).isoformat(),
        "guests": guests,
    }
    return render_template(
        "index.html", rooms=resp.json(), form=form, searched=bool(check_in and check_out)
    )


@app.route("/rooms/<int:room_id>")
def room_detail(room_id: int):
    resp = api("GET", f"/rooms/{room_id}")
    if resp.status_code == 404:
        return render_template("message.html", title="Room not found"), 404
    room = resp.json()
    today = date.today()
    form = {
        "check_in": request.args.get("check_in") or today.isoformat(),
        "check_out": request.args.get("check_out") or (today + timedelta(days=1)).isoformat(),
        "guests": request.args.get("guests", "1"),
    }
    return render_template("room.html", room=room, form=form)


@app.post("/book")
def book():
    payload = {
        "room_id": int(request.form["room_id"]),
        "guest_name": request.form["guest_name"].strip(),
        "email": request.form["email"].strip(),
        "check_in": request.form["check_in"],
        "check_out": request.form["check_out"],
        "guests": int(request.form["guests"]),
    }
    resp = api("POST", "/bookings", json=payload)
    if resp.status_code == 201:
        return redirect(url_for("confirmation", booking_id=resp.json()["id"]))
    flash(error_message(resp), "error")
    return redirect(
        url_for(
            "room_detail",
            room_id=payload["room_id"],
            check_in=payload["check_in"],
            check_out=payload["check_out"],
            guests=payload["guests"],
        )
    )


@app.route("/booking/<int:booking_id>")
def confirmation(booking_id: int):
    resp = api("GET", f"/bookings/{booking_id}")
    if resp.status_code == 404:
        return render_template("message.html", title="Booking not found"), 404
    return render_template("confirmation.html", booking=resp.json())


@app.route("/my-bookings")
def my_bookings():
    email = request.args.get("email", "").strip()
    bookings = []
    if email:
        resp = api("GET", "/bookings", params={"email": email})
        if resp.status_code == 200:
            bookings = resp.json()
        else:
            flash(error_message(resp), "error")
    return render_template("my_bookings.html", bookings=bookings, email=email)


@app.post("/booking/<int:booking_id>/cancel")
def cancel(booking_id: int):
    email = request.form.get("email", "")
    resp = api("POST", f"/bookings/{booking_id}/cancel")
    flash(
        "Booking cancelled." if resp.status_code == 200 else error_message(resp),
        "success" if resp.status_code == 200 else "error",
    )
    return redirect(url_for("my_bookings", email=email))


@app.route("/health")
def health():
    return {"status": "ok"}


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, debug=True)
