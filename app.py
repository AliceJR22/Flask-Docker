from __future__ import annotations

import logging
import os
import re
import sqlite3
from pathlib import Path
from urllib.parse import quote_plus, urlsplit

from flask import Flask, abort, render_template, request

from scraper import Expert, ScrapeError, scrape_experts
from storage import (
    get_expert,
    initialize_database,
    list_experts,
    save_expert_youtube_details,
    save_experts,
)


DEFAULT_LIMIT = 12
MAX_LIMIT = 100
DEFAULT_URL = "https://www.spacefoundation.org/events/the-state-of-space/"


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("FLASK_SECRET_KEY") or os.urandom(32),
        DATABASE=os.environ.get(
            "EXPERTS_DATABASE", str(Path(app.instance_path) / "experts.sqlite3")
        ),
    )
    if test_config:
        app.config.update(test_config)

    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    initialize_database(app.config["DATABASE"])

    @app.get("/")
    def index():
        return render_template(
            "index.html",
            experts=list_experts(app.config["DATABASE"]),
            form={"url": DEFAULT_URL, "limit": str(DEFAULT_LIMIT), "mode": "retain"},
            errors=[],
            notice=None,
            notice_kind="success",
        )

    @app.post("/search")
    def search():
        form = {
            "url": request.form.get("url", "").strip(),
            "limit": request.form.get("limit", "").strip(),
            "mode": request.form.get("mode", "").strip(),
        }
        errors: list[str] = []
        limit: int | None = None

        if not form["url"]:
            errors.append("Enter a website address.")
        else:
            try:
                parsed_url = urlsplit(form["url"])
            except ValueError:
                parsed_url = None
            if (
                parsed_url is None
                or parsed_url.scheme not in {"http", "https"}
                or not parsed_url.hostname
                or parsed_url.username
                or parsed_url.password
            ):
                errors.append("Enter a valid public URL beginning with http:// or https://.")

        if not re.fullmatch(r"[0-9]+", form["limit"]):
            errors.append("Enter a whole-number record limit.")
        else:
            limit = int(form["limit"])
            if not 1 <= limit <= MAX_LIMIT:
                errors.append(f"Choose a limit between 1 and {MAX_LIMIT}.")
        if form["mode"] not in {"retain", "replace"}:
            errors.append("Choose whether to retain or replace the saved collection.")

        notice = None
        notice_kind = "success"
        if not errors:
            try:
                experts = scrape_experts(form["url"])[:limit]
                if not experts:
                    notice = "No experts were found. Your saved collection has not changed."
                    notice_kind = "info"
                else:
                    count = save_experts(app.config["DATABASE"], experts, form["mode"])
                    verb = "collected into" if form["mode"] == "retain" else "saved in"
                    notice = (
                        f"{len(experts)} expert{'s' if len(experts) != 1 else ''} "
                        f"{verb} your collection. {count} total saved."
                    )
            except ScrapeError as error:
                notice = str(error)
                notice_kind = "error"
            except sqlite3.Error:
                app.logger.exception("Could not save the expert collection")
                notice = "The results could not be saved. Your previous collection is unchanged."
                notice_kind = "error"

        return (
            render_template(
                "index.html",
                experts=list_experts(app.config["DATABASE"]),
                form=form,
                errors=errors,
                notice=notice,
                notice_kind=notice_kind,
            ),
            400 if errors else 200,
        )

    @app.route("/experts/<int:expert_id>", methods=["GET", "POST"])
    def expert_profile(expert_id: int):
        expert = get_expert(app.config["DATABASE"], expert_id)
        if expert is None:
            abort(404)

        form = {
            "youtube_url": expert["youtube_url"] or "",
            "youtube_description": expert["youtube_description"] or "",
            "youtube_transcript": expert["youtube_transcript"] or "",
        }
        errors: list[str] = []
        notice = None
        notice_kind = "success"

        if request.method == "POST":
            form = {
                "youtube_url": request.form.get("youtube_url", "").strip(),
                "youtube_description": request.form.get(
                    "youtube_description", ""
                ).strip(),
                "youtube_transcript": request.form.get(
                    "youtube_transcript", ""
                ).strip(),
            }
            if form["youtube_url"]:
                try:
                    youtube_url = urlsplit(form["youtube_url"])
                except ValueError:
                    youtube_url = None
                if (
                    youtube_url is None
                    or youtube_url.scheme not in {"http", "https"}
                    or youtube_url.hostname
                    not in {
                        "youtube.com",
                        "www.youtube.com",
                        "m.youtube.com",
                        "music.youtube.com",
                        "youtu.be",
                        "youtube-nocookie.com",
                        "www.youtube-nocookie.com",
                    }
                    or youtube_url.username
                    or youtube_url.password
                ):
                    errors.append("Enter a valid YouTube video URL.")

            if not errors:
                try:
                    saved = save_expert_youtube_details(
                        app.config["DATABASE"],
                        expert_id,
                        form["youtube_url"],
                        form["youtube_description"],
                        form["youtube_transcript"],
                    )
                    if not saved:
                        abort(404)
                    expert = get_expert(app.config["DATABASE"], expert_id)
                    notice = "YouTube details saved to this expert's profile."
                except sqlite3.Error:
                    app.logger.exception("Could not save YouTube details")
                    notice = "The YouTube details could not be saved. Please try again."
                    notice_kind = "error"

        return render_template(
            "expert_profile.html",
            expert=expert,
            form=form,
            errors=errors,
            notice=notice,
            notice_kind=notice_kind,
            youtube_search_url=(
                "https://www.youtube.com/results?search_query="
                + quote_plus(f"{expert['name']} space expert")
            ),
        ), 400 if errors else 200

    logging.getLogger("werkzeug").setLevel(logging.INFO)
    return app


app = create_app()


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
