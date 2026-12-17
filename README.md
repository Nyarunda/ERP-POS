# ERP-POS: Kenyan supermarket POS on ERPNext + POSNext

*Changing this repo? Read [AGENTS.md](AGENTS.md) first. How each module works: [docs/SystemGuide/](docs/SystemGuide/README.md). Plans: [specs/roadmap.md](specs/roadmap.md).*

| Folder | What it is |
|---|---|
| `apps/supermarket_ke` | Frappe app with the Kenyan supermarket features. It handles M-Pesa till payments (callbacks, STK push, and checks that each receipt is real and used once), scale label formats, KRA VAT templates, an 80 mm receipt, and eTIMS-aware printing. |
| `apps/barcode_resolver` | Small bridge that lets POSNext read weighing-scale labels using `supermarket_ke`'s formats. |
| `posnext_mpesa` | Patch for POSNext. It adds an M-Pesa dialog to the payment screen and fixes weighed quantities being rounded to whole kilograms. |
| `docker` | Image and Compose files to run everything locally. |

Stack (pinned, tested together): **Frappe v15.130.1**, **ERPNext v15.129.0**, **POSNext** `version-15` at commit `4314b03`. For KRA eTIMS, add Navari's [kenya-compliance](https://github.com/navariltd/kenya-compliance) app (see below).

## Run locally with Docker

You need Docker with Compose v2, about 8 GB of free RAM and about 15 GB of disk.

The ERP-POS image is **downloaded ready-made**. GitHub builds, tests and publishes it for every change as
`ghcr.io/nyarunda/erp-pos`, so there is nothing to build on your PC. The first download is about 1 GB; after that,
an update downloads only the parts that changed (about 40 MB when only our apps changed).

```bash
git clone https://github.com/Nyarunda/ERP-POS.git
cd ERP-POS

# Download the images and start everything
docker compose -f docker/compose.yaml pull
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
* **POSNext:** http://localhost:8080/pos, log in as Administrator, or as the demo cashier **cashier@duka.test** / **Cashier@2026**. The cashier only has POSNext's cashier role.

The site is called `frontend` and comes with demo data:
* company *Duka Supermarket Ltd*;
* POS Profile *Till 1*;
* a sandbox M-Pesa till called *Demo Till*;
* three items: tomatoes and mince sold by weight, and a soda.

### Test a sale

1. Open http://localhost:8080/pos, choose **Till 1** and click **Open Shift**.
2. Scan or type a scale label in the item search and press Enter. Auto-add is on by default:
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

### Automated check (about 20 seconds)

```bash
docker compose -f docker/compose.yaml exec backend bench --site frontend execute supermarket_ke.tests.smoke.run
```

This runs 24 checks covering scale labels, M-Pesa rules, VAT, returns and refunds, the reconciliation report, the receipt and callback security. It uses your site's current prices and ignores promotions, so it works on a real shop too. Every section runs even if one fails. The run ends with either `SMOKE TEST PASSED` or `SMOKE TEST FAILED` plus a short list of what failed and why. Everything it creates is rolled back, so you can run it any time.

**Printable report.** Each run is also saved as an HTML report in ERPNext's files. The end of the output shows where:

```
Report saved: /private/files/smoke-test-20261214-201805.html
  open in ERPNext:  /app/file/d2dcf35578
  copy to your PC:  docker compose -f docker/compose.yaml cp backend:/home/frappe/.../smoke-test-20261214-201805.html .
```

* To view or print it later in ERPNext, search for **File**, filter by name `smoke-test`, open one, then click its link and print it (Ctrl+P, or *Save as PDF*). Reports are private, so only System Managers can open them.
* To get it on your PC, run the `copy to your PC` command, then open the file in a browser.

GitHub runs the same test on every push (see *Actions*) and attaches the report to each run as **smoke-test-report**.

### Accountant tools

* **M-Pesa Till Reconciliation** report (desk search bar). For a till and time window it shows every payment received, which sale used it and the cashier. It also totals money not yet used and **M-Pesa on sales without a receipt**, which should always be 0.
* **Mpesa Refund**: when a sale paid by M-Pesa is returned with an M-Pesa refund, a *Pending* refund is created with the original receipt code and payer. Send the money back (reversal or B2C), then set the refund to *Refunded* with the reference.

### Everyday commands

```bash
C="docker compose -f docker/compose.yaml"
$C ps                                    # status
$C logs -f backend                       # app logs
$C exec backend bench --site frontend console        # Python console
$C exec backend bash -lc "cd apps/supermarket_ke && ../../env/bin/python -m pytest supermarket_ke/tests -q"   # unit tests
git pull && $C pull && $C up -d        # update (create-site runs migrate)
$C down                                  # stop and keep data
$C down -v                               # stop and DELETE all data
```

## Adding KRA eTIMS

Add this line to `docker/apps.json`, then build the image yourself (see *Build the image yourself*):

```json
{ "url": "https://github.com/navariltd/kenya-compliance", "branch": "main" }
```

Install it on the site:

```bash
docker compose -f docker/compose.yaml exec backend bench --site frontend install-app kenya_compliance
```

Then set up your eTIMS OSCU device details as described in its README.

## Production server

You need a Linux server with Docker, ports 80 and 443 open, and a domain (e.g. `erp.yourshop.co.ke`) whose DNS points at the server.

```bash
git clone https://github.com/Nyarunda/ERP-POS.git && cd ERP-POS
cp docker/.env.example docker/.env      # set SITE_NAME and strong passwords
P="docker compose -f docker/compose.yaml -f docker/compose.prod.yaml --env-file docker/.env"
$P pull && $P up -d
$P logs -f create-site
```

This setup differs from the local one:
* **HTTPS** via Caddy with free automatic Let's Encrypt certificates.
* Passwords come from `docker/.env`, and no demo data is loaded.
* Containers restart on their own.
* A **daily backup** of the database and files is kept for 7 days in the `sites` volume. Also copy backups off the server.

On each **Mpesa Till**, set *Public Site URL* to `https://<SITE_NAME>` and *Proxies in Front of ERPNext* to **2**.

## A new server in one command

On a fresh Ubuntu or Debian server (for example Contabo), as root:

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/Nyarunda/ERP-POS/main/docker/server/install.sh)
```

It secures the server, installs Docker, writes `docker/.env` with random passwords, starts ERP-POS (as a service or
for one shop) and installs the `erp-pos` command (`status`, `logs`, `update`, `backup`). Steps for SSH keys, DNS and
Cloudflare: `docs/SystemGuide/Deployment.md`.

## As a service (SaaS): a Control Center and a site per shop

The **Control Center** at `admin.<your domain>` onboards shops. Each shop gets its own site at
`<shop>.<your domain>` on the same server, with its own database. Guide: `docs/SystemGuide/ControlCenter.md`.

**Try it on your PC:**

```bash
docker compose -f docker/compose.yaml -f docker/compose.saas.yaml pull
docker compose -f docker/compose.yaml -f docker/compose.saas.yaml up -d
docker compose -f docker/compose.yaml -f docker/compose.saas.yaml logs -f create-site   # ends "Control Center ready"
```

Open `http://admin.localhost:8080` (use your `HTTP_PORT`, e.g. 8088) and sign in as Administrator / admin. Then go to
**Control Center** and click **Onboard a Shop**. After 5 to 15 minutes the shop opens at
`http://<address>.localhost:8080`. Browsers send `*.localhost` to your own PC. In this mode the demo site `frontend` is
not served; run the plain `compose.yaml` again to get it back.

**On a server:**
1. Point a wildcard DNS record `*.<your domain>` and `admin.<your domain>` at the server.
2. In `docker/.env`, set `SITE_NAME` and `ADMIN_SITE` to `admin.<your domain>`, `PLATFORM_DOMAIN` to `<your domain>`,
   `ACME_EMAIL`, and strong passwords.
3. Run:

```bash
S="docker compose -f docker/compose.yaml -f docker/compose.prod.yaml -f docker/compose.saas.yaml -f docker/compose.saas-prod.yaml --env-file docker/.env"
$S pull && $S up -d
```

Each shop's HTTPS certificate is issued on its first visit, only for shops the Control Center knows. The workers hold
the database root password, because they create shop databases.

## Which image, and building it yourself

`ERP_POS_IMAGE` chooses the image (in `docker/.env` or the shell):

| Value | What it is |
|---|---|
| `ghcr.io/nyarunda/erp-pos:main` (default) | The latest tested `main` |
| `ghcr.io/nyarunda/erp-pos:<branch>`, e.g. `:feature-saas-control-center` | A branch under review, to try it before merging |
| `ghcr.io/nyarunda/erp-pos:sha-<7 letters>` | One exact tested build: pin this on a server |

```powershell
$env:ERP_POS_IMAGE = "ghcr.io/nyarunda/erp-pos:feature-saas-control-center"
docker compose -f docker/compose.yaml pull; docker compose -f docker/compose.yaml up -d
```

**Build the image yourself** only when changing the code or `docker/apps.json`:

```bash
docker compose -f docker/compose.yaml -f docker/compose.build.yaml up -d --build
```

The first build downloads and compiles everything (long on a PC). After that, the Dockerfile's layers mean a change
to our apps rebuilds in a few minutes, and a change to the POSNext patch rebuilds only POSNext.

## Going live: checklist
* On the **Mpesa Till**, set the Daraja keys and switch it to Production. Set the *Public Site URL* to your HTTPS domain, then click **Register C2B URLs**.
* In POSNext's **POS Settings** for each profile, tick **Tax Inclusive**. The demo does this for *Till 1*.
* Set **Scale PLU** on weighed items and match the label formats to your scales in **Supermarket POS Settings**.
* **M-Pesa:** on a Sandbox till, click **Simulate Payment (Sandbox)**. The payment should arrive from Safaricom within seconds. Then switch to Production keys and click **Register C2B URLs**.
* **Callback security:** set *Check Caller IP* to **Log only** for a week. If the Error Log shows no unexpected IPs, switch to **Block**.
* **Cashiers:** give each one their own login with only the **POSNext Cashier** role, and add them to the POS Profile's users (**Applicable for Users**): a cashier sees M-Pesa payments and sends prompts only on their own tills, and a till with nobody listed is open to all. The app gives this role "select" access to accounts, which ERPNext needs to complete a sale.
* **First real payment:** pay KES 1 to the till from a phone, check it appears on the till and in **Mpesa Callback Log** as *Processed*, then sell with it. Check **Mpesa Callback Log** (*Failed*) every day; it should be empty.
* **Server:** pin the image (`ERP_POS_IMAGE=...:sha-<commit>` in `docker/.env`) and copy the daily backups (`sites/<site>/private/backups`) off the server every day.
* **Silent printing:** to print to the thermal printer without a dialog, install QZ Tray on the till and run POSNext's *Setup QZ Certificate* once. Until then POSNext logs a harmless "QZ Tray certificate not found" message.
* **Versions** are pinned in `docker/Dockerfile` and `docker/apps.json`. To upgrade, change them together, make sure CI's "POSNext patch applies" check passes, then rebuild and re-test. CI checks every Monday whether the newest POSNext still accepts the patch.

More detail is in `apps/supermarket_ke/README.md` and `posnext_mpesa/README.md`.

## Credits

`docker/Dockerfile`, `docker/compose.yaml` and `docker/resources/*` are adapted from [frappe_docker](https://github.com/frappe/frappe_docker) (MIT, Frappe Technologies). POSNext is by BrainWise (AGPL-3.0). It is downloaded during the build and patched; its code is not stored in this repository.
