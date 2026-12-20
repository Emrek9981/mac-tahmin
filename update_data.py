import csv, io, json, urllib.request, datetime

LIGLER = {
 "E0": "İngiltere Premier Lig", "E1": "İngiltere Championship", "E2": "İngiltere League One",
 "E3": "İngiltere League Two", "SC0": "İskoçya Premiership", "D1": "Almanya Bundesliga",
 "D2": "Almanya 2. Bundesliga", "I1": "İtalya Serie A", "I2": "İtalya Serie B",
 "SP1": "İspanya La Liga", "SP2": "İspanya Segunda", "F1": "Fransa Ligue 1", "F2": "Fransa Ligue 2",
 "N1": "Hollanda Eredivisie", "B1": "Belçika Pro League", "P1": "Portekiz Primeira Liga",
 "T1": "Türkiye Süper Lig", "G1": "Yunanistan Süper Lig",
}

bugun = datetime.date.today()
bas = bugun.year if bugun.month >= 7 else bugun.year - 1
sezon = lambda y: "%02d%02d" % (y % 100, (y + 1) % 100)
SEZONLAR = [sezon(bas - 2), sezon(bas - 1), sezon(bas)]  # son 3 sezon


def tarih(s):
    for f in ("%d/%m/%Y", "%d/%m/%y"):
        try:
            return datetime.datetime.strptime(s.strip(), f).date().isoformat()
        except ValueError:
            pass
    return None


def sayi(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


KAPANIS = [("PSCH", "PSCD", "PSCA"), ("AvgCH", "AvgCD", "AvgCA"), ("B365CH", "B365CD", "B365CA"),
           ("PSH", "PSD", "PSA"), ("AvgH", "AvgD", "AvgA"), ("B365H", "B365D", "B365A")]
FIKSTUR = [("AvgH", "AvgD", "AvgA"), ("PSH", "PSD", "PSA"), ("B365H", "B365D", "B365A")]


def oran(r, adaylar=KAPANIS):
    """Oranlardan marjı çıkarılmış 1-0-2 olasılıklarını verir."""
    for a, b, c in adaylar:
        try:
            x = [float(r[a]), float(r[b]), float(r[c])]
        except (KeyError, ValueError, TypeError):
            continue
        if min(x) > 1.0:
            s = sum(1 / v for v in x)
            return [round(1 / v / s, 3) for v in x]
    return [None, None, None]


cikti = {"updated": datetime.datetime.utcnow().isoformat(), "leagues": {}}
for kod, ad in LIGLER.items():
    maclar = []
    for s in SEZONLAR:
        url = f"https://www.football-data.co.uk/mmz4281/{s}/{kod}.csv"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            ham = urllib.request.urlopen(req, timeout=30).read().decode("utf-8-sig", "replace")
        except Exception as e:
            print("ATLANDI", url, e)
            continue
        for r in csv.DictReader(io.StringIO(ham)):
            try:
                d = tarih(r["Date"])
                if d and r["HomeTeam"] and r["AwayTeam"]:
                    maclar.append([d, r["HomeTeam"], r["AwayTeam"], int(r["FTHG"]), int(r["FTAG"]), sayi(r.get("HST")), sayi(r.get("AST")), *oran(r)])
            except (KeyError, ValueError, TypeError):
                continue
    if maclar:
        cikti["leagues"][kod] = {"name": ad, "m": maclar}
        print(kod, len(maclar), "mac")

fx = []
try:
    req = urllib.request.Request("https://www.football-data.co.uk/fixtures.csv", headers={"User-Agent": "Mozilla/5.0"})
    ham = urllib.request.urlopen(req, timeout=30).read().decode("utf-8-sig", "replace")
    for r in csv.DictReader(io.StringIO(ham)):
        d = tarih(r.get("Date") or "")
        if d and r.get("Div") in LIGLER and r.get("HomeTeam") and r.get("AwayTeam"):
            fx.append([r["Div"], d, r["HomeTeam"], r["AwayTeam"], *oran(r, FIKSTUR)])
    print("fikstur", len(fx))
except Exception as e:
    print("FIKSTUR ATLANDI", e)
cikti["fx"] = fx

with open("data.json", "w", encoding="utf-8") as f:
    json.dump(cikti, f, ensure_ascii=False, separators=(",", ":"))
