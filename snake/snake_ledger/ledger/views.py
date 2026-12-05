import json
import os
from datetime import timedelta
from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from .models import Debt, Payment


UZ_MONTHS = {
    1: "Yanvar",
    2: "Fevral",
    3: "Mart",
    4: "Aprel",
    5: "May",
    6: "Iyun",
    7: "Iyul",
    8: "Avgust",
    9: "Sentabr",
    10: "Oktabr",
    11: "Noyabr",
    12: "Dekabr",
}

DEFAULT_SETTINGS = {
    "club_name": "SNAKE GAME CLUB",
    "club_subtitle": "ONLAYN QARZ DAFTAR",
    "owner_name": "Sardor Aliyev",
    "owner_role": "Klub egasi",
    "currency_label": "so'm",
    "daily_goal": 500000,
    "default_payment_method": "cash",
    "auto_cap_payment": True,
    "show_paid_in_ledger": True,
    "service_presets": [
        "PS5 VIP xona (3 soat)",
        "PS5 Standard (2 soat)",
        "PC Zona (5 soat)",
        "Ichimliklar",
        "Snacklar",
    ],
}


def get_settings_file_path():
    base = getattr(settings, "BASE_DIR", os.getcwd())
    return os.path.join(base, "club_settings.json")


def load_club_settings():
    path = get_settings_file_path()
    merged = dict(DEFAULT_SETTINGS)
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                saved = json.load(f)
            if isinstance(saved, dict):
                merged.update(saved)
        except Exception:
            pass
    if not isinstance(merged.get("service_presets"), list) or not merged["service_presets"]:
        merged["service_presets"] = list(DEFAULT_SETTINGS["service_presets"])
    return merged


def save_club_settings(data: dict):
    current = load_club_settings()
    if "club_name" in data and str(data["club_name"]).strip():
        current["club_name"] = str(data["club_name"]).strip()
    if "club_subtitle" in data and str(data["club_subtitle"]).strip():
        current["club_subtitle"] = str(data["club_subtitle"]).strip()
    if "owner_name" in data and str(data["owner_name"]).strip():
        current["owner_name"] = str(data["owner_name"]).strip()
    if "owner_role" in data and str(data["owner_role"]).strip():
        current["owner_role"] = str(data["owner_role"]).strip()
    if "currency_label" in data and str(data["currency_label"]).strip():
        current["currency_label"] = str(data["currency_label"]).strip()
    if "daily_goal" in data:
        goal = int(data["daily_goal"] or 0)
        if goal >= 1000:
            current["daily_goal"] = goal
    if "default_payment_method" in data and data["default_payment_method"] in ("cash", "click", "payme"):
        current["default_payment_method"] = data["default_payment_method"]
    if "auto_cap_payment" in data:
        current["auto_cap_payment"] = bool(data["auto_cap_payment"])
    if "show_paid_in_ledger" in data:
        current["show_paid_in_ledger"] = bool(data["show_paid_in_ledger"])
    if "service_presets" in data and isinstance(data["service_presets"], list):
        cleaned = [str(x).strip() for x in data["service_presets"] if str(x).strip()]
        if cleaned:
            current["service_presets"] = cleaned[:15]

    path = get_settings_file_path()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(current, f, ensure_ascii=False, indent=2)
    return current


def build_debt_entries(debt: Debt):
    local_dt = timezone.localtime(debt.created_at).strftime("%Y-%m-%d %H:%M")
    extra_entries = []
    extra_total = 0

    if debt.note:
        for line in debt.note.splitlines():
            if line.startswith("[+"):
                try:
                    header_part, rest = line.split("]", 1)
                    inside = header_part[2:].strip()
                    parts = [p.strip() for p in inside.split("|")]
                    amt = int("".join(ch for ch in parts[0] if ch.isdigit()) or 0)
                    dt_str = parts[1] if len(parts) > 1 else local_dt
                    body_str = rest.strip()
                    service_str = body_str
                    note_str = ""
                    if " — " in body_str:
                        service_str, note_str = body_str.split(" — ", 1)
                    extra_entries.append({
                        "date": dt_str,
                        "amount": amt,
                        "service": service_str or "Qo'shimcha qarz",
                        "note": note_str,
                        "is_initial": False,
                    })
                    extra_total += amt
                except Exception:
                    extra_entries.append({
                        "date": local_dt,
                        "amount": 0,
                        "service": line,
                        "note": "",
                        "is_initial": False,
                    })

    initial_amount = max(int(debt.total_amount) - extra_total, 0)
    initial_service = debt.service
    if extra_entries and " + " in debt.service:
        initial_service = debt.service.split(" + ", 1)[0]

    initial_note = ""
    if debt.note:
        plain_notes = [l for l in debt.note.splitlines() if not l.startswith("[+")]
        initial_note = "\n".join(plain_notes).strip()

    return [
        {
            "date": local_dt,
            "amount": initial_amount,
            "service": initial_service,
            "note": initial_note,
            "is_initial": True,
        },
        *extra_entries,
    ]


def serialize_debt(debt: Debt):
    entries = build_debt_entries(debt)
    return {
        "id": debt.id,
        "customer_name": debt.customer_name,
        "phone": debt.phone,
        "service": debt.service,
        "note": debt.note,
        "entries": entries,
        "total_amount": int(debt.total_amount),
        "paid_amount": int(debt.paid_amount),
        "remaining_amount": int(debt.remaining_amount),
        "status": debt.status,
        "status_label": debt.get_status_display(),
        "created_at": timezone.localtime(debt.created_at).isoformat(),
        "payments": [
            {
                "id": p.id,
                "debt_id": debt.id,
                "customer_name": debt.customer_name,
                "phone": debt.phone,
                "service": p.debt.service,
                "amount": int(p.amount),
                "method": p.method,
                "method_label": p.get_method_display(),
                "note": p.note,
                "created_at": timezone.localtime(p.created_at).isoformat(),
            }
            for p in debt.payments.all()
        ],
    }


def shift_month(year: int, month: int, delta: int):
    idx = (year * 12 + (month - 1)) + delta
    return idx // 12, (idx % 12) + 1


def build_state_payload():
    club_settings = load_club_settings()
    now = timezone.localtime(timezone.now())
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    debts = list(Debt.objects.prefetch_related("payments").all())
    payments = list(Payment.objects.select_related("debt").all())

    total_active_debt = sum(int(d.remaining_amount) for d in debts)
    active_debtors_count = sum(1 for d in debts if int(d.remaining_amount) > 0)
    added_today = sum(
        int(d.total_amount) for d in debts if timezone.localtime(d.created_at) >= today_start
    )
    collected_today = sum(
        int(p.amount) for p in payments if timezone.localtime(p.created_at) >= today_start
    )
    collected_month = sum(
        int(p.amount) for p in payments if timezone.localtime(p.created_at) >= month_start
    )
    collected_total = sum(int(p.amount) for p in payments)

    weekly = []
    weekday_uz = ["Du", "Se", "Cho", "Pa", "Ju", "Sha", "Ya"]
    for i in range(6, -1, -1):
        day_dt = now - timedelta(days=i)
        d_start = day_dt.replace(hour=0, minute=0, second=0, microsecond=0)
        d_end = d_start + timedelta(days=1)
        day_sum = sum(
            int(p.amount)
            for p in payments
            if d_start <= timezone.localtime(p.created_at) < d_end
        )
        label = "Bugun" if i == 0 else ("Kecha" if i == 1 else weekday_uz[day_dt.weekday()])
        weekly.append({"label": label, "amount": day_sum})

    monthly_stats = []
    for offset in range(-5, 1):
        y, m = shift_month(now.year, now.month, offset)
        key = f"{y:04d}-{m:02d}"
        month_debts = [
            d for d in debts
            if timezone.localtime(d.created_at).year == y and timezone.localtime(d.created_at).month == m
        ]
        month_payments = [
            p for p in payments
            if timezone.localtime(p.created_at).year == y and timezone.localtime(p.created_at).month == m
        ]

        added_sum = sum(int(d.total_amount) for d in month_debts)
        collected_sum = sum(int(p.amount) for p in month_payments)
        remaining_sum = sum(int(d.remaining_amount) for d in month_debts)
        cash_sum = sum(int(p.amount) for p in month_payments if p.method == "cash")
        click_sum = sum(int(p.amount) for p in month_payments if p.method == "click")
        payme_sum = sum(int(p.amount) for p in month_payments if p.method == "payme")

        monthly_stats.append({
            "key": key,
            "label": f"{UZ_MONTHS[m]} {y}",
            "short_label": UZ_MONTHS[m][:3],
            "debts_count": len(month_debts),
            "payments_count": len(month_payments),
            "added_amount": added_sum,
            "collected_amount": collected_sum,
            "remaining_amount": remaining_sum,
            "cash_amount": cash_sum,
            "click_amount": click_sum,
            "payme_amount": payme_sum,
        })

    return {
        "mode": "production",
        "settings": club_settings,
        "kpis": {
            "total_debt": total_active_debt,
            "active_debtors": active_debtors_count,
            "added_today": added_today,
            "collected_today": collected_today,
            "collected_month": collected_month,
            "collected_total": collected_total,
            "records_count": len(debts),
            "payments_count": len(payments),
        },
        "weekly": weekly,
        "monthly_stats": monthly_stats,
        "debts": [serialize_debt(d) for d in debts],
        "payments": [
            {
                "id": p.id,
                "debt_id": p.debt.id,
                "customer_name": p.debt.customer_name,
                "phone": p.debt.phone,
                "service": p.debt.service,
                "amount": int(p.amount),
                "method": p.method,
                "method_label": p.get_method_display(),
                "note": p.note,
                "created_at": timezone.localtime(p.created_at).isoformat(),
            }
            for p in payments
        ],
    }


def index_view(request):
    return render(request, "ledger/index.html")


@require_http_methods(["GET"])
def api_state(request):
    return JsonResponse(build_state_payload())


@csrf_exempt
@require_http_methods(["POST"])
def api_save_settings(request):
    try:
        data = json.loads(request.body.decode("utf-8"))
    except Exception:
        return JsonResponse({"error": "Noto'g'ri JSON"}, status=400)

    updated = save_club_settings(data)
    return JsonResponse({"settings": updated, "state": build_state_payload()})


@csrf_exempt
@require_http_methods(["POST"])
def api_create_debt(request):
    try:
        data = json.loads(request.body.decode("utf-8"))
    except Exception:
        return JsonResponse({"error": "Noto'g'ri JSON"}, status=400)

    customer_name = (data.get("customer_name") or "").strip()
    phone = (data.get("phone") or "").strip()
    service = (data.get("service") or "").strip()
    note = (data.get("note") or "").strip()

    try:
        total_amount = int(data.get("total_amount") or 0)
    except (ValueError, TypeError):
        return JsonResponse({"error": "Summa noto'g'ri formatda."}, status=400)

    if not customer_name or not phone or not service or total_amount <= 0:
        return JsonResponse(
            {"error": "Mijoz ismi, telefon, xizmat va 0 dan katta summa majburiy."},
            status=400,
        )

    debt = Debt.objects.create(
        customer_name=customer_name,
        phone=phone,
        service=service,
        note=note,
        total_amount=total_amount,
    )
    return JsonResponse({"debt": serialize_debt(debt), "state": build_state_payload()}, status=201)


@csrf_exempt
@require_http_methods(["POST"])
def api_add_more_debt(request, debt_id: int):
    try:
        debt = Debt.objects.get(pk=debt_id)
    except Debt.DoesNotExist:
        return JsonResponse({"error": "Qarz topilmadi."}, status=404)

    try:
        data = json.loads(request.body.decode("utf-8"))
    except Exception:
        return JsonResponse({"error": "Noto'g'ri JSON"}, status=400)

    try:
        extra_amount = int(data.get("amount") or 0)
    except (ValueError, TypeError):
        return JsonResponse({"error": "Summa noto'g'ri formatda."}, status=400)

    extra_service = (data.get("service") or "").strip()
    extra_note = (data.get("note") or "").strip()

    if extra_amount <= 0:
        return JsonResponse({"error": "Qo'shiladigan summa 0 dan katta bo'lishi kerak."}, status=400)

    debt.total_amount = int(debt.total_amount) + extra_amount
    if extra_service:
        debt.service = f"{debt.service} + {extra_service}"

    stamp = timezone.localtime(timezone.now()).strftime("%Y-%m-%d %H:%M")
    log_line = f"[+{extra_amount} | {stamp}] {extra_service or 'Qo‘shimcha qarz'}{(' — ' + extra_note) if extra_note else ''}"
    debt.note = f"{debt.note}\n{log_line}".strip() if debt.note else log_line
    debt.save(update_fields=["total_amount", "service", "note"])
    debt.recalculate()

    return JsonResponse({"debt": serialize_debt(debt), "state": build_state_payload()}, status=201)


@csrf_exempt
@require_http_methods(["POST", "PUT"])
def api_update_debt(request, debt_id: int):
    try:
        debt = Debt.objects.get(pk=debt_id)
    except Debt.DoesNotExist:
        return JsonResponse({"error": "Qarz topilmadi."}, status=404)

    try:
        data = json.loads(request.body.decode("utf-8"))
    except Exception:
        return JsonResponse({"error": "Noto'g'ri JSON"}, status=400)

    customer_name = (data.get("customer_name") or debt.customer_name).strip()
    phone = (data.get("phone") or debt.phone).strip()
    service = (data.get("service") or debt.service).strip()
    note = (data.get("note") if "note" in data else debt.note) or ""
    total_amount = int(data.get("total_amount") or debt.total_amount)

    if not customer_name or not phone or not service or total_amount <= 0:
        return JsonResponse({"error": "Ma'lumotlar to'liq yoki to'g'ri emas."}, status=400)

    debt.customer_name = customer_name
    debt.phone = phone
    debt.service = service
    debt.note = note.strip()
    debt.total_amount = total_amount
    debt.save(update_fields=["customer_name", "phone", "service", "note", "total_amount"])
    debt.recalculate()

    return JsonResponse({"debt": serialize_debt(debt), "state": build_state_payload()})


@csrf_exempt
@require_http_methods(["POST"])
def api_add_payment(request, debt_id: int):
    try:
        debt = Debt.objects.get(pk=debt_id)
    except Debt.DoesNotExist:
        return JsonResponse({"error": "Qarz topilmadi."}, status=404)

    try:
        data = json.loads(request.body.decode("utf-8"))
    except Exception:
        return JsonResponse({"error": "Noto'g'ri JSON"}, status=400)

    club_settings = load_club_settings()
    amount = int(data.get("amount") or 0)
    method = data.get("method") or club_settings.get("default_payment_method") or "cash"
    note = (data.get("note") or "").strip()

    if method not in ("cash", "click", "payme"):
        method = "cash"

    if amount <= 0:
        return JsonResponse({"error": "To'lov summasi 0 dan katta bo'lishi kerak."}, status=400)

    if club_settings.get("auto_cap_payment", True) and amount > debt.remaining_amount:
        amount = debt.remaining_amount

    Payment.objects.create(
        debt=debt,
        amount=amount,
        method=method,
        note=note or "To'lov qabul qilindi",
    )
    debt.recalculate()

    return JsonResponse({"debt": serialize_debt(debt), "state": build_state_payload()}, status=201)


@csrf_exempt
@require_http_methods(["DELETE", "POST"])
def api_delete_payment(request, payment_id: int):
    try:
        payment = Payment.objects.select_related("debt").get(pk=payment_id)
    except Payment.DoesNotExist:
        return JsonResponse({"error": "To'lov topilmadi."}, status=404)

    debt = payment.debt
    payment.delete()
    debt.recalculate()
    return JsonResponse({"deleted": True, "state": build_state_payload()})


@csrf_exempt
@require_http_methods(["DELETE", "POST"])
def api_delete_debt(request, debt_id: int):
    try:
        debt = Debt.objects.get(pk=debt_id)
    except Debt.DoesNotExist:
        return JsonResponse({"error": "Qarz topilmadi."}, status=404)

    debt.delete()
    return JsonResponse({"deleted": True, "state": build_state_payload()})


@csrf_exempt
@require_http_methods(["POST"])
def api_clear_records(request):
    Payment.objects.all().delete()
    Debt.objects.all().delete()
    return JsonResponse({"cleared": True, "state": build_state_payload()})