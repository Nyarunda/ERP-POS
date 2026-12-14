# ERP-POS: Kenyan supermarket POS on ERPNext + POSNext

| Folder | What it is |
|---|---|
| `apps/supermarket_ke` | Frappe app with the Kenyan supermarket features. It handles M-Pesa till payments (callbacks, STK push, and checks that each receipt is real and used once), scale label formats, KRA VAT templates, an 80 mm receipt, and eTIMS-aware printing. |
| `apps/barcode_resolver` | Small bridge that lets POSNext read weighing-scale labels using `supermarket_ke`'s formats. |
| `posnext_mpesa` | Patch for POSNext. It adds an M-Pesa dialog to the payment screen and fixes weighed quantities being rounded to whole kilograms. |
| `docker` | Image and Compose files to run everything locally. |

Stack: ERPNext **v15** with POSNext `version-15`. For KRA eTIMS, add Navari's [kenya-compliance](https://github.com/navariltd/kenya-compliance) app (see below).

## Run locally with Docker

You need Docker with Compose v2, about 8 GB of free RAM and about 15 GB of disk.

```bash
git clone https://github.com/Nyarunda/ERP-POS.git
cd ERP-POS

# 1. Build the image (first time takes 15–30 minutes)
docker compose -f docker/compose.yaml build

# 2. Start everything
docker compose -f docker/compose.yaml up -d

# Watch the site being created; it ends with "Demo ready ..."
docker compose -f docker/compose.yaml logs -f create-site
```

If port 8080 is taken or reserved (common on Windows: *"bind: An attempt was made to access a socket in a way forbidden"*), choose another port:

```powershell
# PowerShell
$env:HTTP_PORT = "8088"
docker compose -f docker/compose.yaml up -d
```
```bash
# Linux / macOS
HTTP_PORT=8088 docker compose -f docker/compose.yaml up -d
```

and use that port in the addresses below.

Then open:
* **ERPNext desk:** http://localhost:8080, log in as **Administrator** / **admin**
* **POSNext:** http://localhost:8080/pos

The site is called `frontend` and comes with demo data:
* company *Duka Supermarket Ltd*;
* POS Profile *Till 1*;
* a sandbox M-Pesa till called *Demo Till*;
* three items: tomatoes and mince sold by weight, and a soda.

### Test a sale

1. Open http://localhost:8080/pos, choose **Till 1** and click **Open Shift**.
2. In the item search, switch on **auto-add**. Then type or scan a scale label and press Enter:
   * `2100123007356`: 0.735 kg of tomatoes at KES 120/kg
   * `2200045004508`: a KES 450 price label, which gives 0.75 kg of mince
3. Make the till "receive" a customer's M-Pesa payment. Send it before you open the M-Pesa dialog, or while it's open, since the list refreshes every few seconds:
   ```bash
   docker compose -f docker/compose.yaml exec backend \
     bench --site frontend execute supermarket_ke.demo.pay --kwargs "{'amount': 450, 'name': 'WANJIKU'}"
   ```
4. Click **Checkout**, then tap **M-Pesa**. Wanjiku's KES 450 is ticked automatically. Click **Use selected**, then **Complete Payment**.
5. In the desk, open **Mpesa Till Payment**. The payment is now *Claimed* against the new Sales Invoice.

To test the real callback URL the way Safaricom would call it, replace `<TOKEN>` with the *Callback Token* shown on the **Mpesa Till** form:

```bash
curl -X POST "http://localhost:8080/api/method/supermarket_ke.till.callbacks.c2b_confirm?t=<TOKEN>" \
  -H "Host: frontend" -H "Content-Type: application/json" \
  -d '{"TransID":"TLX1TEST01","TransTime":"20261214120000","TransAmount":"200","MSISDN":"2547 ***** 123","FirstName":"AMOS"}'
```

### Everyday commands

```bash
C="docker compose -f docker/compose.yaml"
$C ps                                    # status
$C logs -f backend                       # app logs
$C exec backend bench --site frontend console        # Python console
$C exec backend bash -lc "cd apps/supermarket_ke && ../../env/bin/python -m pytest supermarket_ke/tests -q"   # unit tests
$C build && $C up -d                    # rebuild after code changes (create-site runs migrate)
$C down                                  # stop and keep data
$C down -v                               # stop and DELETE all data
```

## Adding KRA eTIMS

Add this line to `docker/apps.json`, then rebuild with `--build`:

```json
{ "url": "https://github.com/navariltd/kenya-compliance", "branch": "main" }
```

Install it on the site:

```bash
docker compose -f docker/compose.yaml exec backend bench --site frontend install-app kenya_compliance
```

Then set up your eTIMS OSCU device details as described in its README.

## Going live: checklist

* Use real passwords and HTTPS. The Compose file here is for local testing only. For production, see [frappe_docker](https://github.com/frappe/frappe_docker).
* On the **Mpesa Till**, set the Daraja keys and switch it to Production. Set the *Public Site URL* to your HTTPS domain, then click **Register C2B URLs**.
* In POSNext's **POS Settings** for each profile, tick **Tax Inclusive**. The demo does this for *Till 1*.
* Set **Scale PLU** on weighed items and match the label formats to your scales in **Supermarket POS Settings**.
* After a POSNext update, rebuild the image. The patch is re-applied during the build, and the build fails loudly if it no longer fits.

More detail is in `apps/supermarket_ke/README.md` and `posnext_mpesa/README.md`.

## Credits

`docker/Dockerfile`, `docker/compose.yaml` and `docker/resources/*` are adapted from [frappe_docker](https://github.com/frappe/frappe_docker) (MIT, Frappe Technologies). POSNext is by BrainWise (AGPL-3.0). It is downloaded during the build and patched; its code is not stored in this repository.
