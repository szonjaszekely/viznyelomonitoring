"""Publish only the two approved measurements from a Walise export."""
import csv
from datetime import datetime, timedelta, timezone
from io import BytesIO, TextIOWrapper
import json
import math
import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from urllib.request import urlopen
from zipfile import BadZipFile, ZipFile
from zoneinfo import ZoneInfo

WALISE = "https://app.walise.com:5173"
ZONE = ZoneInfo("Europe/Budapest")
UTC = timezone.utc
METRICS = ("Distance", "Air temperature")
HISTORY = timedelta(days=30)


def read_measurements(path, start, end):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = csv.reader(handle)
        for row in rows:
            if not row or row[0].strip() not in ("Timestamp", "Time"):
                continue
            if row[0].strip() == "Time":
                headers = [label.strip() for label in row]
                columns = {
                    "Distance": headers.index("FMU20-Csatorna – Distance (cm)"),
                    "Air temperature": headers.index("FMU20-Csatorna – Air temperature (°C)"),
                }
                date_format, source_zone = "%Y-%m-%d %H:%M:%S", ZONE
            else:
                headers = [tuple(part.strip() for part in label.splitlines()) for label in row]
                columns = {name: headers.index(("FMU20-Csatorna", name)) for name in METRICS}
                date_format, source_zone = "%Y/%m/%d %H:%M:%S", UTC
            break
        else:
            raise ValueError("Walise time header missing.")

        measurements = {}
        for row in rows:
            if not row:
                continue
            instant = datetime.strptime(row[0].strip(), date_format).replace(tzinfo=source_zone).astimezone(UTC)
            if not start <= instant <= end:
                continue
            values = {}
            for name, index in columns.items():
                if index < len(row) and row[index].strip():
                    value = float(row[index])
                    if math.isfinite(value):
                        values[name] = value
            if values:
                milliseconds = int(instant.timestamp() * 1000)
                measurements.setdefault(milliseconds, {}).update(values)
    return [{"time": time, "values": values} for time, values in sorted(measurements.items())]


def export(path, start, end):
    from playwright.sync_api import sync_playwright

    credentials = {
        "Username": os.environ["WALISE_USERNAME"],
        "Password": os.environ["WALISE_PASSWORD"],
        "Organisation": os.environ["WALISE_ORGANISATION"],
    }
    if not all(credentials.values()):
        raise RuntimeError("Walise Actions secrets are missing.")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context(accept_downloads=True, timezone_id="Europe/Budapest")
        page = context.new_page()
        welcome = page.get_by_role("dialog", name="Welcome to the new WALISE", exact=True)
        page.add_locator_handler(
            welcome, lambda: welcome.get_by_role("button", name="Later", exact=True).click()
        )
        page_tour = page.get_by_role("button", name="Not now", exact=True)
        page.add_locator_handler(page_tour, lambda: page_tour.click())
        print("Walise: signing in.", flush=True)
        page.goto(WALISE + "/login", wait_until="domcontentloaded")
        for label, value in credentials.items():
            page.get_by_label(label, exact=True).fill(value)
        privacy_agreement = page.get_by_role(
            "checkbox", name="I have read and accept the privacy policy", exact=True
        )
        if privacy_agreement.is_visible():
            privacy_agreement.check()
            print("Walise: privacy checkbox checked.", flush=True)
        failures = []
        page.on("response", lambda response: failures.append(response.status)
                if response.status >= 400 and response.request.resource_type in ("fetch", "xhr") else None)
        page.get_by_role("button", name="Login", exact=True).click()
        try:
            page.wait_for_url(lambda url: urlsplit(url).hostname == urlsplit(WALISE).hostname
                              and urlsplit(url).path.rstrip("/") != "/login")
        except Exception:
            print(f"Walise: sign-in stayed on the login form. HTTP errors: {sorted(set(failures))}", flush=True)
            for category, pattern in (
                ("invalid credentials", r"invalid|incorrect|wrong password|unauthorized"),
                ("privacy confirmation", r"must accept|please accept|must agree"),
                ("verification challenge", r"captcha|verify you are human"),
            ):
                if page.get_by_text(re.compile(pattern, re.I)).first.is_visible():
                    print(f"Walise: {category} message visible.", flush=True)
            raise
        print("Walise: opening the export form.", flush=True)
        page.goto(WALISE + "/export", wait_until="domcontentloaded")
        print("Walise: setting the export interval.", flush=True)

        fields = page.locator("select.join-item")
        fields.nth(9).wait_for()
        if fields.count() != 10:
            raise RuntimeError("Unexpected Walise date controls.")
        expected = []
        for instant in (start, end):
            local = instant.astimezone(ZONE)
            expected.extend(map(str, (local.year, local.month - 1, local.day, local.hour, local.minute)))
        for field, value in zip(fields.all(), expected):
            field.select_option(value=value)
        if [field.input_value() for field in fields.all()] != expected:
            raise RuntimeError("Walise did not retain the requested interval.")
        print("Walise: selecting CSV and the two measurements.", flush=True)
        page.get_by_role("button", name="CSV", exact=True).click()
        print("Walise: CSV selected.", flush=True)
        for name in METRICS:
            label = re.compile(rf"^{re.escape(name)}(?:\s+[0-9]+\s+[0-9]+\s+[0-9]+)?$")
            checkbox = page.get_by_role("checkbox", name=label)
            if not checkbox.is_checked():
                checkbox.locator("xpath=..").click()
            if not checkbox.is_checked():
                raise RuntimeError("Walise did not retain the measurement selection.")
            print(f"Walise: selected {name}.", flush=True)
        print("Walise: downloading the selected measurements.", flush=True)
        with page.expect_download(timeout=120_000) as event:
            page.get_by_role("button", name="Export", exact=True).click()
        event.value.save_as(path)
        browser.close()


RAIN_BASE = "https://odp.met.hu/climate/observations_hungary/10_minutes"
RAIN_FEEDS = ("recent/HABP_10M_27815_akt.zip", "now/HABP_10M_27815_now.zip")


def rain_measurements(start, end):
    samples = {}
    first, last = (instant.strftime("%Y%m%d%H%M") for instant in (start, end))
    for feed in RAIN_FEEDS:
        try:
            with urlopen(f"{RAIN_BASE}/{feed}", timeout=20) as response:
                archive = response.read(8_000_001)
            if len(archive) > 8_000_000:
                raise ValueError("Unexpected archive size")
            with ZipFile(BytesIO(archive)) as bundle:
                for item in bundle.infolist():
                    if not item.filename.endswith(".csv"):
                        continue
                    with bundle.open(item) as source:
                        rows = csv.reader(TextIOWrapper(source, encoding="utf-8-sig"), delimiter=";")
                        for row in rows:
                            if len(row) < 3 or row[0].strip() != "27815":
                                continue
                            stamp = row[1].strip()
                            if not first < stamp <= last:
                                continue
                            instant = datetime.strptime(stamp, "%Y%m%d%H%M").replace(tzinfo=UTC)
                            value = float(row[2].strip())
                            if math.isfinite(value) and value >= 0:
                                samples[int(instant.timestamp() * 1000)] = value
        except (OSError, ValueError, BadZipFile) as error:
            print(f"HungaroMet {feed}: {type(error).__name__}")
    return [{"time": time, "mm": mm} for time, mm in sorted(samples.items())]


def main():
    now = datetime.now(UTC)
    end = now.replace(minute=1, second=0, microsecond=0)
    if end > now:
        end -= timedelta(hours=1)
    start = end - HISTORY
    with TemporaryDirectory() as directory:
        raw = Path(directory) / "walise.csv"
        export(raw, start, end)
        points = read_measurements(raw, start, end)
    if not points:
        raise RuntimeError("Walise returned no publishable measurements.")
    destination = Path("_site/measurements.json")
    destination.parent.mkdir(exist_ok=True)
    destination.write_text(json.dumps(points, separators=(",", ":")), encoding="utf-8")
    print(f"Prepared {len(points)} public measurement timestamps.")
    rain = rain_measurements(now - HISTORY, now)
    destination.with_name("rain.json").write_text(json.dumps(rain, separators=(",", ":")), encoding="utf-8")
    print(f"Prepared {len(rain)} HungaroMet observations.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        from traceback import extract_tb

        frames = extract_tb(error.__traceback__)
        location = next(frame.lineno for frame in reversed(frames) if Path(frame.filename).name == "cloud_export.py")
        raise SystemExit(f"Walise export failed ({type(error).__name__}, line {location}).") from None
