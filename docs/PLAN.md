# Credit Risk Analytics – Proje Planı

> Durum: **Onay bekliyor** · Tarih: 2026-11-28 · Sürüm: 1.0
> Bu doküman 1–8. aşama kararlarının tamamını içerir. Onaylandıktan sonra uygulama **Faz 0**'dan başlar; ilerleme `PROGRESS.md`'de izlenir.

---

## 1. Amaç

Kaggle "Home Credit Default Risk" verisiyle, bir bankanın risk ekibi için **uçtan uca, AI destekli kredi riski analizi** sistemi kurmak:

```
Kaggle CSV ─► Python (simülasyon + yükleme) ─► SQL Server (raw → clean → analytics / ai)
                                                   ├─► Power BI Desktop (rapor)
                                                   ├─► Excel özet (Python üretir)
                                                   └─► Claude (yorum, anomali, what-if → pptx/docx/xlsx → Gmail taslağı)
```

**Neden:** Staj / genç çalışan başvuruları için GitHub'da gösterilebilir, mülakatta anlatılabilir bir portföy projesi.

**Başarı:** Veri SQL'de temiz; Power BI ana sorulara net cevap veriyor; iş sorusu sorulunca rapor + sunum + mail taslağı otomatik hazırlanıyor; GitHub'da düzenli README; Ahmet her adımı anlatabiliyor.

**Başarısızlık sayılır:** Sistem çalışıyor ama anlaşılmıyor; süreç karışık/stresli; rapor sıradan görünüyor; AI/otomasyon belli olmuyor.

### Ana iş soruları (KPI)
1. Genel temerrüt oranı (ana KPI)
2. Hangi müşteri grubunda (meslek, gelir tipi, eğitim, yaş grubu, cinsiyet, bölge notu) risk en yüksek / en düşük
3. Kredi/gelir ve taksit/gelir oranı arttıkça risk nasıl değişiyor, eşik var mı
4. Nakit kredi vs döner kredi risk farkı
5. Yönetime 3–4 maddelik öneri (korunan özelliklere dayalı öneri yok)

---

## 2. Karar kaydı

| No | Karar |
|---|---|
| D-001 | Veri: Kaggle Home Credit Default Risk. İlk faz yalnızca `application_train` (~307 bin satır, 122 sütun). Diğer 6 tablo Faz 9'da. `application_test` kullanılmaz (TARGET yok). |
| D-002 | Proje konumu: `C:\Users\User\Documents\Projeler\credit-risk-analytics` (genel `CLAUDE.md` otomatik yüklenir). |
| D-003 | SQL instance: `localhost` (MSSQLSERVER, 2025 Enterprise Developer). `MSSQLSERVER01` Manual/durdurulmuş; `SQLEXPRESS`'e dokunulmaz. |
| D-004 | Veritabanı `CreditRiskDW`, collation `Latin1_General_100_CI_AS_SC_UTF8`, recovery `SIMPLE`, varsayılan veri klasörü. Sunucu RAM sınırı 12 GB. |
| D-005 | Katmanlar: `raw` → `clean` → `analytics` + `ops` (izleme) + `ai` (Claude'un okuduğu view'lar). |
| D-006 | Tek doğruluk kaynağı: hesaplar SQL'de; Power BI yalnızca toplamlardan oran (DAX); Excel formülsüz snapshot; Python iş hesabı yapmaz; Claude sayı üretmez. |
| D-007 | Metrik sözlüğü Bölüm 5'teki gibi. Min. grup büyüklüğü 1.000; NULL/XNA → `Unknown`; eşik = lift ≥ 1,25'in ilk aşıldığı bant. |
| D-008 | Simülasyon: 24 ay (2024-12 … 2026-11), seed 42. İlk 12 ay `applications_history.csv`, sonraki 12 ay aylık dosya. Yerleştirilmiş anomaliler: 2026-03 (döner kredi payı artışı), 2026-08 (yüksek kredi/mal fiyatı yoğunlaşması; D-024 ile değişti). Yeni satır uydurulmaz, sadece aylara dağılım yönlendirilir. |
| D-009 | Yeni ay dosyaları `TARGET` içerir (gerçekte sonuç aylar sonra bilinir; README'de basitleştirme olarak belirtilir). |
| D-010 | Veri kalitesi: satır reddi yalnızca kritik kurallarda (Bölüm 7.3). Dosya: 5.000–25.000 satır; karantina > %5 → dosya FAILED. |
| D-011 | Idempotency: SHA-256 hash ile aynı dosya atlanır; aynı ad + farklı içerik → o yüklemenin satırları transaction içinde silinip yeniden yüklenir. |
| D-012 | Power BI Desktop (ücretsiz), Import modu, PBIP formatı, 5 sayfa + isteğe bağlı What-If sayfası (onaylandı). Tema B "Navy & Amber". |
| D-013 | Claude–SQL: `sqlcmd` + salt-okunur `claude_reader` (Mixed Mode açılacak). Değişiklikler sadece numaralı scriptlerle ve onayla. |
| D-014 | Sıfır halüsinasyon: sayılar `facts.json`'dan kodla basılır; çıktıdaki her sayı doğrulanır; her slaytta kaynak notu. |
| D-015 | Mail A: Claude + Gmail bağlantısı → taslak; gönderim her seferinde onaylı (ayar yapıldı). Mail B: Python + Gmail uygulama şifresi (Credential Manager) → hata/uyarı ve sabit şablonlu zamanlanmış raporlar. Alıcılar yalnızca izin listesi. |
| D-016 | Zamanlama: Windows Görev Zamanlayıcı. AI yorumlu raporlar `claude -p` ile (sadece taslak). |
| D-017 | Dil: teknik isimler İngilizce, kod yorumları Türkçe, raporlar İngilizce (`--lang tr` ile Türkçe), açıklamalar Türkçe. |
| D-018 | GitHub: hesap `Ahmet-Turhan` (bilgisayarda kayıtlı kimlik bilgisi bulundu). Repo önce **private**, bitince kontrol sonrası **public**. Ham veri, `.pbix`, veri önbelleği, gizli bilgiler asla yüklenmez. |
| D-019 | Cinsiyet / aile durumu yalnızca tanımlayıcı; öneri listesinde kullanılmaz. |
| D-020 | **(Yeni öneri)** Oran bantları (decile sınırları) ilk 12 aylık geçmiş veriden **bir kez** hesaplanıp `analytics.ref_ratio_band` tablosunda sabitlenir. Neden: Her yeni ayda yeniden hesaplanırsa bant sınırları kayar ve aylar karşılaştırılamaz hale gelir. |
| D-021 | **(Yeni öneri)** Claude'un okuduğu view'lar ayrı `ai` şemasında (`ai.vw_kpi_overall` vb.). Neden: `claude_reader`'a tek satırla "sadece `ai` şemasını oku" yetkisi verilir; fact/ham tablolara erişim teknik olarak kapanır. |
| D-022 | **(Yeni öneri)** Git commit e-postası olarak GitHub'ın gizli "noreply" adresi kullanılır; gerçek e-posta public repoda görünmez. `gh` (GitHub CLI) kurulmaz; repo GitHub web sitesinden oluşturulur. |
| D-023 | Üçüncü oran `credit_to_goods = amt_credit / amt_goods_price` (fact + `ref_ratio_band`, script 016). Neden: profilde kredi/gelir ve taksit/gelir bantları lift 1,25'e ulaşmıyor (en yüksek 1,14 / 1,10); kredi/mal fiyatı en üst bantta ~1,58. İki eski oran kalır, "zayıf ayırıcı" bulgusu raporlanır. |
| D-024 | 2026-08 anomalisi: kredi/gelir yerine `credit_to_goods > 1,25` grubunun ağırlığı ×3 (döner kredi 2026-03 ×2). Neden: en üst kredi/gelir bandı ortalamadan **az** temerrüt ediyor; eski senaryo riski artırmazdı. Ayrıntı: docs/simulation.md. |
| D-025 | `credit_to_goods` bantları sabit iş bantları: ≤1,00 · 1,00–1,10 · 1,10–1,20 · 1,20–1,25 · >1,25 (sağdan kapalı). Neden: başvuruların ~%35'i tam 1,00 → dilim (decile) sınırları çakışıyor. Kredi/gelir ve taksit/gelir 10 dilim kalır. |
| D-026 | Anomali ve DQ z-skoru binom standart hatasıyla: `(p − p_ref) / sqrt(p_ref(1−p_ref)/n)`, referans önceki 6 ay birleşik. Neden: 6 aylık örneklem std'si gürültüde |z|≈3 sahte alarm üretti. |
| D-027 | Power BI projesi `tools/build_pbip.py` ile koddan üretilir (TMDL model + PBIR sayfalar); Desktop iskeleti şema sürümlerini verir. Kartlar `FORMAT(..., "en-US")` metin ölçüleriyle dil ayarından bağımsız. |
| D-028 | Anomali görüntü işareti `|z| > 3` (3 metrik × çok ay → `|z| > 2` tesadüfen 2–3 sahte alarm üretir); DQ uyarısı `|z| > 2` kalır. |
| D-029 | Anomali referansı = o metrikte **işaretlenmemiş** önceki 6 ay (birleşik oran). Hesap `analytics.anomaly_monthly` tablosunda, `usp_build_anomaly_monthly` her yüklemede sırayla yeniden kurar; DQ z-skoru da buradan okur. Neden: anomali ayı sonraki ayların referansına girince 13 işaretin 8'i "yankı" alarmıydı. |
| D-030 | `claude_reader` şifresi `tools/set_secret.py --generate` ile rastgele üretilir ve sadece Credential Manager'da durur (kimsenin bilmesi gerekmez; yenilemek için `--force`). Login şifresi SQL'e parametreyle gider. What-If yordamına `@max_credit_to_goods` eklendi (eşiği olan tek oran). |
| D-031 | Gmail bağlantısı (Mail A) dosya eklerini sessizce düşürüyor (iki deneme, `get_draft` ile doğrulandı). Mail A taslağı sadece metin + dosya yolları; ekli raporlar Mail B (Python + uygulama şifresi, Faz 7). What-If hesabı tek yerde: `ai.fn_whatif_policy` (yordam + Power BI senaryo tablosu). |
| D-032 | Otomasyon Windows Görev Zamanlayıcı ile (oturum açıkken, şifre saklanmaz). Haftalık özet sabit şablonlu (Claude yok, token yok); aylık AI değerlendirmesi sadece yeni yükleme varsa `claude -p` ile, dar izin listesi, sadece Gmail taslağı. Her görev sonucu log + hata/bitiş Mail B bildirimi. |

---

## 3. Ortam

| Bileşen | Durum | Not |
|---|---|---|
| SQL Server 2025 Enterprise Developer (`localhost`) | ✅ | Collation sunucuda `Turkish_CI_AS` → veritabanı Latin1 UTF-8 ile kurulur; geçici tablolarda `COLLATE DATABASE_DEFAULT` kullanılır. |
| SSMS 22 | ✅ | |
| ODBC Driver 17 & 18, sqlcmd | ✅ | Python ve scriptler ODBC 18 kullanır (`TrustServerCertificate=yes`, yerel bağlantı). |
| Git 2.56 | ✅ | Global `user.name` / `user.email` boş → Faz 0'da ayarlanır. |
| Python | ❌ | `winget install -e --id Python.Python.3.13` (onayla). Projede her zaman `.venv\Scripts\python.exe`. |
| Node.js 24, VS Code | ✅ | Node gerekmez. |
| Power BI Desktop, Excel, Word | ✅ (eski projeden bilgi) | Faz 0'da doğrulanır. |
| Donanım | 32 GB RAM, C: ~654 GB boş | |

---

## 4. Klasör mimarisi

```
credit-risk-analytics/
├─ CLAUDE.md                     projeye özel kurallar (Ek A)
├─ PROGRESS.md                   durum + karar kaydı (Ek B)
├─ DATA_DICTIONARY.md            semantik sözlük
├─ README.md                     GitHub vitrini
├─ requirements.txt
├─ .gitignore                    (Ek C)
├─ .claude/
│  ├─ settings.json              proje izinleri (query.ps1 serbest)
│  └─ skills/                    /kpi-summary, /segment-risk, /anomaly-check, /what-if,
│                                /pipeline-status, /monthly-review, /report-tr
├─ config/
│  ├─ settings.toml              sunucu, DB, eşikler, yollar (şifre YOK)
│  ├─ schema_application.json    beklenen sütun listesi ve tipleri
│  └─ mail_allowlist.local.txt   🔒 izinli alıcılar
├─ data/                         🔒 tamamı
│  ├─ source/                    Kaggle zip + açılmış CSV'ler (salt-okunur)
│  ├─ pending/                   simülasyonun ürettiği, sırası gelmemiş aylık dosyalar
│  ├─ inbox/                     "gelen kutusu"
│  ├─ archive/YYYY/              başarıyla yüklenen orijinaller
│  └─ rejected/                  reddedilen dosyalar + sebep .txt
├─ sql/                          000_ … 015_ numaralı scriptler (Bölüm 6.6)
├─ src/
│  ├─ common/                    config okuma, DB bağlantısı, loglama
│  ├─ simulation/                build_months.py
│  ├─ pipeline/                  cli, discover, validate, load, archive, notify
│  └─ reporting/                 collect_facts, build_xlsx, build_pptx, build_docx, verify_numbers, send_mail
├─ tests/                        pytest + fixtures/ (bilerek bozulmuş küçük CSV'ler)
├─ tools/
│  ├─ query.ps1                  claude_reader ile salt-okunur sorgu (≤200 satır)
│  ├─ run_sql.ps1                numaralı scriptleri sırayla çalıştırır, schema_version'a yazar
│  ├─ backup_db.ps1              tam yedek → backups/
│  ├─ set_secret.ps1             gizli bilgiyi Credential Manager'a yazdırır (gizli giriş)
│  └─ check_secrets.py           commit öncesi gizli bilgi taraması (git hook)
├─ scheduler/                    Görev Zamanlayıcı XML tanımları + register_tasks.ps1
├─ powerbi/
│  ├─ CreditRisk.pbip (+ .Report/, .SemanticModel/)   veri önbelleği 🔒
│  └─ theme_navy_amber.json
├─ templates/
│  ├─ theme.json                 TEK renk kaynağı (Power BI, pptx, docx, xlsx buradan okur)
│  ├─ deck_template.pptx
│  └─ report_template.docx
├─ reports/                      🔒 üretilen çıktılar
│  └─ _evidence/                 🔒 ad-hoc sorgu + sonuç kayıtları
├─ docs/
│  ├─ PLAN.md                    bu doküman
│  ├─ simulation.md              simülasyon ve yerleştirilmiş anomaliler
│  ├─ architecture.md            mimari diyagram (README'ye girer)
│  └─ images/                    README ekran görüntüleri
├─ logs/                         🔒
├─ backups/                      🔒
└─ .venv/                        🔒
```

---

## 5. Metrik sözlüğü

| Metrik | Formül | Not |
|---|---|---|
| `applications` | `COUNT(*)` | 1 satır = 1 başvuru |
| `defaults` | `SUM(is_default)` | `TARGET = 1` |
| `default_rate` | `defaults / applications` | Ana KPI |
| `lift` | `segment default_rate / overall default_rate` | 1,5 = ortalamadan %50 riskli |
| `credit_to_income` | `amt_credit / amt_income_total` | |
| `annuity_to_income` | `amt_annuity / amt_income_total` | Periyot belirsiz → varsayım raporda yazılır |
| `age_years` | `-days_birth / 365.25` | Bantlar 20–29, 30–39, 40–49, 50–59, 60+ |
| `employment_years` | `-days_employed / 365.25` | `365243` → NULL + `is_employment_unknown = 1` |
| `approval_rate_whatif` | `kabul edilen / toplam` (what-if senaryosunda) | Sadece `ai.usp_whatif_policy` hesaplar |

**Kurallar:** min. grup 1.000 başvuru (altı "küçük örneklem" işaretli); oranların ortalaması alınmaz (her zaman toplamdan oran); `NULL`/`XNA` → `Unknown`; eşik = lift ≥ 1,25'in ilk aşıldığı sabit bant (D-020).

---

## 6. SQL Server tasarımı

### 6.1 Veritabanı
`CreditRiskDW` · `Latin1_General_100_CI_AS_SC_UTF8` · `SIMPLE` · varsayılan DATA klasörü · sunucu `max server memory = 12288 MB`.

### 6.2 Şemalar
| Şema | İçerik | Kim yazar | Kim okur |
|---|---|---|---|
| `raw` | CSV'nin birebir kopyası, tüm sütunlar `VARCHAR`, sadece INSERT | Python | clean yordamı |
| `clean` | Tiplenmiş, doğrulanmış veri | `clean.usp_load_application` | analytics yordamları |
| `analytics` | Yıldız şema (fact + dim), referans bantlar, Power BI view'ları | analytics yordamları | Power BI |
| `ops` | Yükleme kayıtları, karantina, DQ sonuçları, script sürümleri | Python + yordamlar | Power BI (sayfa 5), `ai` view'ları |
| `ai` | Claude ve Excel'in okuduğu küçük özet view'lar + what-if yordamı | scriptler | `claude_reader`, Excel üretici |

### 6.3 Tablolar

**ops**
| Tablo | Ana sütunlar |
|---|---|
| `ops.load_file` | `load_id INT IDENTITY PK`, `file_name`, `period_start DATE`, `period_end DATE`, `file_hash CHAR(64)`, `row_count`, `status`, `loaded_at DATETIME2` · başarılı hash için benzersiz filtreli indeks |
| `ops.etl_run_log` | `run_id PK`, `load_id FK`, `file_name`, `file_hash`, `period`, `started_at`, `finished_at`, `status` (SUCCESS/WARNING/FAILED/SKIPPED), `failed_step`, `rows_in_file`, `rows_raw`, `rows_clean`, `rows_quarantined`, `default_rate_loaded DECIMAL(9,6)`, `total_credit_loaded DECIMAL(18,2)`, `error_message`, `triggered_by`, `pipeline_version` |
| `ops.quarantine_application` | `quarantine_id BIGINT PK`, `load_id FK`, `source_row_number`, `sk_id_curr_raw`, `reason_code`, `reason_detail`, `raw_row_json NVARCHAR(MAX)`, `created_at` |
| `ops.dq_check_result` | `check_id PK`, `run_id FK`, `check_name`, `severity`, `status` (PASS/WARN/FAIL), `metric_value`, `threshold`, `detail`, `checked_at` |
| `ops.schema_version` | `script_name PK`, `checksum`, `applied_at`, `applied_by` |

**raw**
- `raw.application`: `raw_row_id BIGINT IDENTITY PK`, `load_id`, `source_row_number`, `application_date VARCHAR(20)`, + Kaggle'daki 122 sütun (küçük harf snake_case, `VARCHAR(100)`). Indeks: `load_id`.

**clean**
- `clean.application`: `sk_id_curr INT PK`, `load_id`, `application_date DATE`, `target TINYINT`, kategorik sütunlar `VARCHAR(60)` (`Unknown` dahil), tutarlar `DECIMAL(18,2)`, gün sayıları `INT`, `is_employment_unknown BIT`, `ext_source_1..3 DECIMAL(9,6)`, diğer tüm sütunlar tiplenmiş, `loaded_at`.

**analytics (yıldız şema)**
| Tablo | İçerik |
|---|---|
| `dim_date` | `date_key INT (yyyymmdd) PK`, `date`, `year`, `quarter`, `month`, `month_name`, `year_month CHAR(7)`, `month_start` |
| `dim_contract_type` | `contract_type_key`, `contract_type` |
| `dim_income_type` | `income_type_key`, `income_type` |
| `dim_education` | `education_key`, `education`, `sort_order` |
| `dim_family_status` | `family_status_key`, `family_status` |
| `dim_occupation` | `occupation_key`, `occupation` |
| `dim_gender` | `gender_key`, `gender` |
| `dim_region_rating` | `region_rating_key`, `region_rating` (1–3) |
| `dim_age_band` | `age_band_key`, `age_band`, `min_age`, `max_age`, `sort_order` |
| `ref_ratio_band` | `ratio_name`, `band_no (1–10)`, `lower_bound`, `upper_bound`, `label` (D-020) |
| `fact_application` | `sk_id_curr PK (nonclustered)`, `load_id`, `date_key`, 8 boyut anahtarı, `is_default TINYINT`, `amt_income_total`, `amt_credit`, `amt_annuity`, `amt_goods_price`, `credit_to_income DECIMAL(10,4)`, `annuity_to_income DECIMAL(10,4)`, `credit_to_income_band`, `annuity_to_income_band`, `age_years DECIMAL(5,1)`, `employment_years`, `is_employment_unknown`, `is_outlier_income`, `ext_source_1..3`, `cnt_children`, `flag_own_car`, `flag_own_realty` · **clustered columnstore index** |

Her boyutta `key = 0 → 'Unknown'` satırı bulunur; fact'te boş anahtar olmaz.

### 6.4 İlişkiler
- Tüm ilişkiler **bire-çok**: her `dim_*` (1) → `fact_application` (çok). Power BI'da tek yönlü filtre.
- `ops.load_file` (1) → `raw.application`, `clean.application`, `ops.quarantine_application`, `ops.etl_run_log` (çok) — `load_id` üzerinden.
- Bire-bir ve çoka-çok yok. Faz 9 tabloları (`bureau` vb.) önce `sk_id_curr` bazında özetlenip fact'e bire-bir genişletme olarak bağlanır.

### 6.5 Yordamlar ve view'lar
| Nesne | Görev |
|---|---|
| `clean.usp_load_application @load_id` | raw → clean, tip dönüşümü, satır kuralları, karantina |
| `analytics.usp_refresh_dimensions` | yeni kategori değerlerini boyutlara ekler |
| `analytics.usp_build_ratio_bands` | geçmiş veriden bant sınırlarını bir kez üretir |
| `analytics.usp_build_fact @load_id` | sadece o yüklemenin satırlarını fact'e ekler |
| `ops.usp_run_dq_checks @run_id, @load_id` | mutabakat, karantina oranı, aylık mantık kontrolü |
| `ops.usp_rollback_load @load_id` | bir yüklemenin satırlarını tüm katmanlardan siler (düzeltilmiş dosya senaryosu) |
| `analytics.vw_pbi_*` | Power BI'ın okuduğu fact, dim ve ops view'ları |
| `ai.vw_kpi_overall`, `ai.vw_kpi_monthly`, `ai.vw_segment_risk`, `ai.vw_ratio_bands`, `ai.vw_product_compare`, `ai.vw_anomaly_monthly`, `ai.vw_etl_status`, `ai.vw_dq_summary` | Claude + Excel; her biri < 200 satır |
| `ai.usp_whatif_policy @max_credit_to_income, @max_annuity_to_income` | politika senaryosu: onay oranı vs temerrüt oranı |

### 6.6 Script listesi (`sql/`)
| Script | İçerik |
|---|---|
| `000_server_config.sql` | RAM sınırı, Mixed Mode notu (yönetici + onay) |
| `001_create_database.sql` | `CreditRiskDW` |
| `002_create_schemas.sql` | raw, clean, analytics, ops, ai |
| `003_ops_tables.sql` | ops tabloları |
| `004_raw_application.sql` | raw tablo |
| `005_clean_application.sql` | clean tablo |
| `006_analytics_dimensions.sql` | dim'ler + `ref_ratio_band` + Unknown satırları |
| `007_analytics_fact.sql` | fact + columnstore |
| `008_usp_load_clean.sql` | |
| `009_usp_dimensions_bands_fact.sql` | |
| `010_usp_dq_checks.sql` | |
| `011_usp_rollback_load.sql` | |
| `012_views_powerbi.sql` | |
| `013_views_ai.sql` | |
| `014_usp_whatif.sql` | |
| `015_security_claude_reader.sql` | login + rol + `GRANT SELECT ON SCHEMA::ai` + what-if `EXECUTE` |
| `016_fact_add_credit_to_goods.sql` | fact'e `credit_to_goods` + bant (D-023) |

**Disiplin:** her script tekrar çalıştırılabilir (`IF NOT EXISTS`, `CREATE OR ALTER`); `tools/run_sql.ps1` çalıştırır ve `ops.schema_version`'a yazar; silme/değişiklik içeren scriptlerden önce `tools/backup_db.ps1` ile yedek + `BEGIN TRAN … COMMIT/ROLLBACK`.

### 6.7 Güvenlik
- Pipeline ve scriptler: Windows kimliği (Ahmet). Script çalıştırma her seferinde onaylı.
- Claude analiz: `claude_reader` (SQL login) → yalnızca `ai` şeması. Şifre Credential Manager'da; `tools/query.ps1` okur.
- `raw`/`clean`/`analytics`'e Claude analiz hesabıyla erişemez.

---

## 7. Simülasyon ve yükleme akışı

### 7.1 Simülasyon (`python -m src.simulation build`)
1. `data/source/application_train.csv` okunur (değiştirilmez).
2. Her başvuruya 2024-12 … 2026-11 arasında bir `application_date` atanır (seed 42, ayda ~12.800).
3. Anomali yönlendirmesi: 2026-03'e döner kredilerden ek pay, 2026-08'e kredi/mal fiyatı > 1,25 grubundan ek pay (D-024). Gün, gerçek haftanın günüyle uyumlu. Toplam satır sayısı değişmez.
4. Çıktı: `data/pending/applications_history.csv` (ilk 12 ay) + `applications_2025_12.csv` … `applications_2026_11.csv`.
5. `docs/simulation.md`: yöntem, seed, anomali senaryoları, beklenen etkiler.

### 7.2 Komutlar
| Komut | Görev |
|---|---|
| `python -m src.pipeline release-next` | sıradaki ayı `pending` → `inbox` |
| `python -m src.pipeline run` | inbox'taki her dosyayı işler (7.3) |
| `python -m src.pipeline status` | son yüklemeler |
| `python -m src.pipeline notify-test` | test uyarı maili (Mail B) |

### 7.3 `run` adımları
1. Dosya adı kalıbı (`applications_YYYY_MM.csv` veya `applications_history.csv`); uymayan → `rejected`.
2. SHA-256 → daha önce başarıyla yüklenmişse SKIPPED, arşive.
3. Dosya kontrolü: boş değil · sütunlar `schema_application.json` ile birebir · tarihler dosya dönemiyle uyumlu · satır sayısı 5.000–25.000 (history dosyası için ayrı aralık). Hata → `rejected` + sebep dosyası.
4. `raw`'a parça parça yükleme (`load_id` ile).
5. `clean.usp_load_application` — **satır reddi kuralları:**
   - `sk_id_curr` boş veya daha önce yüklenmiş
   - `target` ∉ {0,1}
   - `application_date` boş veya dönem dışı
   - `amt_income_total` / `amt_credit` boş, 0 veya negatif
   - yaş < 18 veya > 100
   - herhangi bir sütunda **dolu ama tipine çevrilemeyen** değer
   - Normalde boş olan sütunlar hata sayılmaz.
   - Uyarı (satır kalır): uç gelir → `is_outlier_income = 1`.
6. Karantina > %5 → tüm yükleme geri alınır, FAILED.
7. `analytics.usp_refresh_dimensions` + `usp_build_fact`.
8. `ops.usp_run_dq_checks`: mutabakat (raw = clean + karantina), ayın temerrüt oranı z-skoru (|z| > 2 → WARNING).
9. Orijinal dosya → `data/archive/YYYY/`.
10. `etl_run_log` + `logs/pipeline_YYYYMMDD.log`.
11. FAILED, WARNING veya karantina > 0 → Mail B uyarısı. Mail gönderilemezse log'a yazılır, sistem durmaz.

---

## 8. Power BI

- Power BI Desktop, **Import**, kaynak `analytics.vw_pbi_*` (Windows kimliği).
- Model: yıldız şema, tek yönlü filtre, `dim_date` tarih tablosu olarak işaretli.
- Ölçüler tek tabloda (`_Measures`), klasörler: Core · Ratios · Time · DQ. Oranlar daima `DIVIDE(SUM(...), SUM(...))`.
- Sayfalar:
  1. Executive Overview (KPI kartları, aylık trend + anomali vurgusu, en riskli 3 segment)
  2. Segment Risk (alan parametresi ile segment seçimi, lift, küçük örneklem uyarısı)
  3. Affordability Thresholds (bant grafikleri + eşik işareti)
  4. Cash vs Revolving
  5. Pipeline & Data Quality (`etl_run_log`, karantina, DQ)
  6. What-If (isteğe bağlı; Power BI parametresi ile eşik sürgüsü)
- Her sayfada "Son yükleme" kartı. Yenileme elle (Desktop sınırı).
- Kayıt formatı **PBIP**; veri önbelleği `.gitignore`'da. Dışa aktarma: PDF + README için PNG.
- Tema: `templates/theme.json` → `powerbi/theme_navy_amber.json`.

## 9. Excel

- `python -m src.reporting build --xlsx` → `reports/excel/credit_risk_summary_YYYY_MM.xlsx`.
- Sayfalar: About (kaynak, view'lar, üretim zamanı) · KPI Overview · Segment Risk · Thresholds · Monthly Trend · Pipeline & DQ.
- Sadece `ai.*` view değerleri, formül yok, Excel Tablosu formatı, tema renkleri.

---

## 10. AI katmanı

### 10.1 Bağlantı
`tools/query.ps1 "SELECT ... FROM ai.vw_..."` → `claude_reader`, en fazla 200 satır. Ad-hoc sorgu + sonuç `reports/_evidence/YYYYMMDD_HHMM_<konu>/` altına kaydedilir.

### 10.2 Sıfır halüsinasyon protokolü
1. `python -m src.reporting collect` → `reports/<run>/facts.json` (her kayıt: `id`, `value`, `unit`, `source_view`, `query`, `period`, `run_id`, `generated_at`).
2. Claude anlatı metnini `{fact_id}` yer tutucularıyla yazar (`narrative.json`); elle sayı yazmaz.
3. `build` scriptleri yer tutucuları doldurur.
4. `verify_numbers` çıktıdaki tüm sayıları `facts.json` ile karşılaştırır; eşleşmeyen varsa çıktı üretilmez.
5. Her slayt/sayfa altında kaynak notu; raporun sonunda "Assumptions & Method".

### 10.3 Proaktif analiz
- Anomali: `ai.vw_anomaly_monthly` (önceki 6 ay ortalaması ± z-skor; temerrüt oranı, kredi/gelir ortalaması, ürün karışımı). İşaretli ayda Claude segment kırılımıyla sebep arar.
- What-If: `ai.usp_whatif_policy` → onay oranı kaybı vs temerrüt iyileşmesi; Claude yalnızca yorumlar.

### 10.4 Hazır komutlar (`.claude/skills/`)
`/kpi-summary` · `/segment-risk <boyut>` · `/anomaly-check <YYYY-MM>` · `/what-if <kural>` · `/pipeline-status` · `/monthly-review` · `/report-tr`

### 10.5 Çıktılar
| Çıktı | Üreten | Not |
|---|---|---|
| `.pptx` (10 slayt, yerel PowerPoint grafikleri) | `build_pptx.py` | Kapak, özet, KPI, segment, eşik, ürün, anomali, what-if, öneriler, yöntem/kaynak |
| `.docx` + PDF | `build_docx.py` (+ `docx2pdf`, Word) | Detaylı rapor |
| `.xlsx` | `build_xlsx.py` | Bölüm 9 |
| `.md` | Claude | GitHub / notlar |

---

## 11. Mail

| | A – Claude + Gmail bağlantısı | B – Python + uygulama şifresi |
|---|---|---|
| Kullanım | İş sorusu → rapor/sunum → **taslak** | Hata/uyarı mailleri + sabit şablonlu zamanlanmış raporlar |
| Gönderim | Her seferinde onay (`~/.claude/settings.json` `permissions.ask`) | Sadece izin listesi; liste dışı adres kodda reddedilir |
| Gizli bilgi | Yok | Uygulama şifresi yalnızca Credential Manager (`keyring`, servis adı `credit-risk-analytics/gmail`) |
| Hata | — | Gönderilemezse log'a yazılır, pipeline devam eder |

İzin listesi: `config/mail_allowlist.local.txt` (🔒). `CLAUDE.md` yalnızca kuralı içerir, adresi içermez.

## 12. Zamanlanmış görevler (Windows Görev Zamanlayıcı)

| Görev | Zaman | Komut | Sonuç |
|---|---|---|---|
| `CRA_MonthlyLoad` | Ayda bir (demo için elle de) | `release-next` + `run` | Hata/uyarı → Mail B |
| `CRA_WeeklySummary` | Pazartesi 09:00 | `reporting build --xlsx --pdf --send` | Mail B ile Excel/PDF |
| `CRA_MonthlyAIReview` | Ay sonu | `claude -p "/monthly-review"` | pptx/docx + Gmail **taslağı** |

Bilgisayar açık olmalı (uykudan uyandırma ayarı açılır); Claude arayüzünün açık olması gerekmez. Gmail bağlantısının `claude -p` modunda çalıştığı Faz 7'de test edilir; çalışmazsa taslak yerine Mail B ile "rapor hazır" bildirimi gider.

## 13. Git ve GitHub

- `git init` Faz 0'da; önemli adımlarda commit (açıklamalı).
- Commit öncesi `tools/check_secrets.py` (git pre-commit hook): şifre/anahtar kalıpları, e-posta adresleri, `.csv`/`.pbix`/`.bak`/`.abf`, `data/` altındaki her şey → commit durdurulur.
- Repo: GitHub web'den **private** `credit-risk-analytics`; Faz 8'de kontrol + README sonrası **public**. Push/yayın onaylı.
- README: veri Kaggle'dan indirilir (lisans nedeniyle repoda yok), simülasyon basitleştirmeleri, mimari, ekran görüntüleri, nasıl çalıştırılır.

---

## 14. Yol haritası

İşaretler: 👤 = Ahmet'in yapacağı · ⚠️ = onay gerektirir

| Faz | İçerik | Bitiş kriteri |
|---|---|---|
| **0 – Ortam** (1–2 gün) | ⚠️ Python 3.13 kurulumu · ⚠️ klasör iskeleti + `CLAUDE.md`, `PROGRESS.md`, `.gitignore` · ⚠️ Kaggle zip'in `data/source`'a kopyalanıp açılması · ⚠️ SQL RAM sınırı 12 GB · ⚠️ Mixed Mode + servis yeniden başlatma · `.venv` + `requirements.txt` · ⚠️ `git init` + kimlik (noreply) · Power BI/Excel/Word sürüm kontrolü | `python`, `sqlcmd`, `pytest` çalışıyor; ilk commit |
| **1 – Veritabanı temeli** | ⚠️ `001`–`007`, `011` scriptleri | `ops.schema_version` dolu; tablolar boş ve doğru tiplerde |
| **2 – Veri profili + simülasyon** | `application_train` profili (satır, temerrüt oranı, boşluk haritası, XNA, uç değerler) · simülasyon · `docs/simulation.md` | 24 ayın toplamı = kaynak satır sayısı; anomali aylarında beklenen kayma görülüyor |
| **3 – Yükleme hattı** | `src/pipeline` · `008`, `010` · testler (bozuk başlık, boş dosya, aynı dosya 2. kez, düzeltilmiş dosya) | History yüklendi; testler geçiyor; `etl_run_log` doğru |
| **4 – Analitik katman** | `009`, `012` · bantlar · `DATA_DICTIONARY.md` v1 · sözlük-kapsam testi | Fact satırı = clean satırı; genel temerrüt oranı mutabık |
| **5 – Power BI** | Tema JSON · PBIP · 5 (+1) sayfa · PDF/PNG | KPI kartları SQL ile birebir; 👤 rapor incelemesi |
| **6 – AI katmanı + Excel** | ⚠️ `013`–`015` · `query.ps1` · `reporting` modülü · skill komutları · Excel özeti · pptx/docx şablonları | `/monthly-review` → pptx + docx + xlsx + Gmail taslağı; `verify_numbers` geçiyor; 2026-03 ve 2026-08 anomalileri bulunuyor |
| **7 – Otomasyon + Mail B** | 👤 uygulama şifresi oluşturma + `set_secret.ps1` · ⚠️ Görev Zamanlayıcı kayıtları · ⚠️ test uyarı maili · `claude -p` testi | Bir ay gözetimsiz uçtan uca işleniyor; test maili ulaştı |
| **8 – GitHub yayını** | README, mimari diyagram, ekran görüntüleri · gizli bilgi taraması · ⚠️ private push → ⚠️ public | Repo public, temiz tarama |
| **9 – Genişleme** | `bureau`, `bureau_balance`, `previous_application`, `installments_payments`, `credit_card_balance`, `POS_CASH_balance` (müşteri bazında özetleyerek) · geçmiş süresi analizi (MONTHS_BALANCE / DAYS_DECISION min) · 10M+ satır | Yeni özellikler fact'te; performans kabul edilebilir |

**Hedef:** İlk Power BI raporu + ilk sunum Faz 6 sonunda, yaklaşık 2–3 hafta.

---

## 15. Riskler ve önlemler

| Risk | Önlem |
|---|---|
| Sunucu collation'ı Türkçe (`i/İ`) | DB Latin1 UTF-8; geçici tablolarda `COLLATE DATABASE_DEFAULT` |
| Claude'un Windows kimliği sysadmin | Analiz sadece `claude_reader`; değişiklik scriptle + onayla |
| Bant sınırlarının kayması | Sabit `ref_ratio_band` (D-020) |
| Oranların ortalamasının alınması | Kural: her zaman toplamlardan oran; DAX'ta `DIVIDE(SUM, SUM)` |
| Yan tabloların JOIN ile satır şişirmesi | Önce `sk_id_curr` bazında GROUP BY; satır sayısı kontrolü |
| PBIP özelliği önizleme ayarı isteyebilir | Faz 5'te kontrol; olmazsa `.pbix` yerelde, repoda ekran görüntüsü + DAX dışa aktarımı |
| `claude -p` modunda Gmail bağlantısı | Faz 7 testi; yedek: Mail B bildirimi |
| Power BI Desktop otomatik yenilenmez | "Son yükleme" kartı; elle Refresh |
| Gizli bilgi / ham verinin GitHub'a sızması | `.gitignore` + pre-commit taraması + GitHub push protection |
| Kaggle lisansı | Ham veri ve veri içeren dosyalar repoda yok; README'de indirme linki |
| Windows `python` sahte kısayolu | Her zaman `.venv\Scripts\python.exe` |
| Kullanım hakkı (token) | Claude ham satır okumaz; özet view'lar ≤200 satır; `claude -p` ayda bir |

---

## Ek A – `CLAUDE.md` taslağı (proje kökü)

```markdown
# Credit Risk Analytics – Proje Kuralları
Genel kurallar: ../CLAUDE.md (tekrar edilmez). Tam plan: docs/PLAN.md · Durum: PROGRESS.md

## Amaç
Home Credit verisiyle AI destekli kredi riski analizi: Python → SQL Server (raw → clean → analytics/ai) → Power BI + Excel → Claude (yorum, anomali, what-if → pptx/docx/xlsx → Gmail taslağı). Portföy projesi; Ahmet her adımı anlayabilmeli.

## Ortam
- SQL Server: `localhost` (MSSQLSERVER, 2025 Enterprise Developer). `MSSQLSERVER01` ve `SQLEXPRESS` KULLANILMAZ.
- DB: `CreditRiskDW` (Latin1_General_100_CI_AS_SC_UTF8, SIMPLE). Geçici tablolarda `COLLATE DATABASE_DEFAULT`.
- Python: sadece `.venv\Scripts\python.exe`. Paket eklemek = onay + requirements.txt.

## Katmanlar ve tek doğruluk kaynağı
- raw (birebir kopya, sadece INSERT) → clean (tipli) → analytics (fact/dim) → ai (Claude/Excel view'ları) · ops (izleme).
- Hesaplar SQL'de. Power BI: oranlar `DIVIDE(SUM, SUM)`, oran ortalaması YASAK. Excel: formülsüz snapshot. Python: iş hesabı yapmaz.
- Yan tablolar ana tabloya önce `GROUP BY sk_id_curr` ile özetlenip bağlanır; her JOIN'den sonra satır sayısı kontrol edilir.

## SQL güvenliği
- Analiz/sorgu: SADECE `tools/query.ps1` (claude_reader, yalnız `ai` şeması). Ham/clean tabloyu bağlama çekme.
- Değişiklik: SADECE `sql/NNN_*.sql` + `tools/run_sql.ps1`, her seferinde onay. Silme/değişiklik içeren scriptten önce `tools/backup_db.ps1`.
- Scriptler tekrar çalıştırılabilir (`IF NOT EXISTS`, `CREATE OR ALTER`).

## İsimlendirme
- snake_case, küçük harf, İngilizce. Ön ekler: `fact_`, `dim_`, `ref_`, `vw_`, `usp_`. Scriptler `NNN_açıklama.sql`.
- Kod yorumları Türkçe.

## Sıfır halüsinasyon
- Rapor/sunumdaki her sayı `facts.json`'dan gelir; metinde `{fact_id}` yer tutucusu kullan, sayı yazma.
- Çıktıdan önce `verify_numbers` geçmeli. Her slayt/sayfada kaynak: view · dönem · run_id.
- Ad-hoc analiz sorguları `reports/_evidence/` altına kaydedilir. Emin olunmayan yorum "hypothesis" olarak işaretlenir.

## Analiz kuralları
- Metrik tanımları: DATA_DICTIONARY.md. Min. grup 1.000 başvuru.
- Cinsiyet/aile durumu sadece tanımlayıcı; öneride KULLANILMAZ.
- Simüle edilmiş tarihler ve yerleştirilmiş anomaliler (docs/simulation.md) raporda belirtilir.

## Mail
- Alıcılar SADECE `config/mail_allowlist.local.txt` içindeki adresler. Liste dışına gönderim yok.
- Gmail bağlantısı: taslak serbest, gönderme her seferinde onay. Python mail: sadece uyarı + sabit şablonlu raporlar.

## Gizli bilgi ve lisans
- Şifreler sadece Windows Credential Manager'da. Koda, .env'e, config'e, sohbete yazılmaz.
- data/, reports/, logs/, backups/, *.pbix, PBIP veri önbelleği GitHub'a gitmez. Commit öncesi check_secrets çalışır.

## Çıktılar
- Raporlar İngilizce (`--lang tr` ile Türkçe), tema `templates/theme.json` (Navy & Amber).

## İlerleme
- Her oturum sonunda PROGRESS.md güncellenir (durum, karar, sıradaki adım).
```

## Ek B – `PROGRESS.md` taslağı

```markdown
# PROGRESS – Credit Risk Analytics

## Şu an
- Aktif faz: 0 – Ortam
- Sıradaki adım: Python 3.13 kurulumu (onay bekliyor)
- Son güncelleme: 2026-11-28

## Fazlar
- [x] Planlama (1–8. aşama kararları) — docs/PLAN.md
- [ ] 0 – Ortam
- [ ] 1 – Veritabanı temeli
- [ ] 2 – Veri profili + simülasyon
- [ ] 3 – Yükleme hattı
- [ ] 4 – Analitik katman
- [ ] 5 – Power BI
- [ ] 6 – AI katmanı + Excel
- [ ] 7 – Otomasyon + Mail B
- [ ] 8 – GitHub yayını
- [ ] 9 – Genişleme

## Karar kaydı
| No | Tarih | Karar | Neden |
|---|---|---|---|
| D-001 … D-022 | 2026-11-28 | docs/PLAN.md Bölüm 2 | |

## Açık riskler / sorular
- PBIP önizleme ayarı (Faz 5)
- `claude -p` + Gmail bağlantısı (Faz 7)

## Oturum notları
- 2026-11-28: Planlama tamamlandı. Gmail onay ayarı yapıldı, test taslağı oluşturuldu. MSSQLSERVER01 Manual.
```

## Ek C – `.gitignore` taslağı

```gitignore
# veri ve çıktılar (lisans + gizlilik)
data/
reports/
logs/
backups/
*.csv
*.zip
*.bak

# Power BI
*.pbix
**/.pbi/cache.abf
**/.pbi/localSettings.json

# yerel ve gizli
config/*.local.*
.env
.env.*
.claude/settings.local.json

# Python
.venv/
__pycache__/
*.pyc
.pytest_cache/
```

> Not: `tests/fixtures/` altındaki küçük, uydurma test CSV'leri `.gitignore`'da istisna olarak eklenir (`!tests/fixtures/*.csv`); gerçek veri içermez.
