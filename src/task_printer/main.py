"""
Flask API for printing tasks on a thermal receipt printer.

Renders each task as an image (see task_ticket.py) sized to the printer's
paper width, then sends it to an ESC/POS thermal printer.
"""

import logging
import os

from escpos.exceptions import Error as EscposError
from escpos.printer import Usb
from flask import Flask, jsonify, request

from task_printer.task_ticket import create_task_ticket_image_sync

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)

# USB vendor/product ID and profile are specific to the connected printer
# model; override via env vars rather than editing code for a different printer.
USB_VENDOR_ID = int(os.environ.get("TASK_PRINTER_USB_VENDOR_ID", "0x0483"), 16)
USB_PRODUCT_ID = int(os.environ.get("TASK_PRINTER_USB_PRODUCT_ID", "0x5743"), 16)
PRINTER_PROFILE = os.environ.get("TASK_PRINTER_PROFILE", "TM-T20II")

_printer = None


def get_printer():
    """
    Lazily connect to the USB printer, caching the connection.

    Connecting at request time (rather than at import time) means the app
    can still start and serve /health when the printer is unplugged.
    """
    global _printer
    if _printer is None:
        _printer = Usb(USB_VENDOR_ID, USB_PRODUCT_ID, profile=PRINTER_PROFILE)
    return _printer


@app.route("/print-tasks", methods=["POST"])
def print_tasks():
    """
    Endpoint to receive task data and print each as a task ticket.
    Expects a JSON array of task objects with at least a 'title' field
    (see task_ticket.py module docstring for the full task shape).
    """
    tasks = request.get_json(silent=True)

    if not tasks or not isinstance(tasks, list):
        return jsonify({"error": "Invalid input. Expected array of task objects."}), 400

    printed_count = 0
    skipped = []
    for index, task in enumerate(tasks):
        if not isinstance(task, dict) or not task.get("title"):
            skipped.append(index)
            continue

        print_task(task)
        printed_count += 1

    response = {"success": True, "message": f"Successfully printed {printed_count} tasks"}
    if skipped:
        response["skipped_indices"] = skipped
    return jsonify(response), 200


def print_task(task):
    """
    Print a single task as an image, falling back to plain text if image
    rendering or printing fails.
    """
    try:
        task_image = create_task_ticket_image_sync(task)

        printer = get_printer()
        printer.set(align="center")
        printer.image(task_image)
        printer.text("\n")
        printer.cut()
    except Exception:
        logger.exception("Task ticket printing failed, falling back to text")
        print_task_text_fallback(task)


def print_task_text_fallback(task):
    """Fallback text-based printing method, used when image printing fails."""
    printer = get_printer()
    printer.set(align="left")

    breadcrumb = " > ".join(
        part
        for part in (task.get("grand_grand_parent"), task.get("grand_parent"), task.get("parent"))
        if part
    )
    if breadcrumb:
        printer.text(f"{breadcrumb}\n")
    printer.text("-" * 32 + "\n")

    printer.set(font="b")
    printer.text(f"{task['title']}\n")
    printer.set(font="a")

    meta = "!" * (task.get("priority") or 0)
    if task.get("date"):
        meta = f"{meta}  {task['date']}".strip()
    if meta:
        printer.text(f"{meta}\n")

    if task.get("note"):
        printer.text("-" * 32 + "\n")
        printer.text(f"{task['note']}\n")

    printer.text("\n")
    printer.cut()


@app.route("/health", methods=["GET"])
def health_check():
    """Simple health check endpoint. Reports printer connectivity without printing anything."""
    try:
        get_printer()
        printer_status = "connected"
    except EscposError as e:
        printer_status = f"unavailable: {e}"

    return jsonify({"status": "healthy", "service": "task-printer", "printer": printer_status}), 200


def main():
    """Entry point for the `task-printer` console script."""
    debug = os.environ.get("FLASK_DEBUG", "false").lower() == "true"
    app.run(debug=debug, host="0.0.0.0", port=5000)


if __name__ == "__main__":
    main()
