# PROGRESS – Credit Risk Analytics

## Şu an
- Aktif faz: 7 – Otomasyon + Mail B
- Sıradaki adım: Faz 8 – README, check_secrets pre-commit hook (ilk push öncesi zorunlu), GitHub yayını, Power BI PDF/PNG
- Son güncelleme: 2026-11-29

## ⚠️ Public öncesi yapılacaklar (repo private iken sorun yok)
- PROGRESS.md, docs/PLAN.md ve CLAUDE.md İngilizceye çevrilecek ve profesyonel bir proje dokümanı diline getirilecek (sohbet tarzı notlar, "Ahmet onaylar / ben hazırlarım" gibi iş bölümü ifadeleri temizlenecek).
- Public yapmadan hemen önce: `python tools/check_secrets.py --history` temiz olmalı.

## Fazlar
- [x] Planlama (1–8. aşama kararları) — docs/PLAN.md
- [x] 0 – Ortam (check_secrets hook'u hariç → Faz 8 öncesi zorunlu)
- [x] 1 – Veritabanı temeli
- [x] 2 – Veri profili + simülasyon
- [x] 3 – Yükleme hattı
- [x] 4 – Analitik katman
- [x] 5 – Power BI (PDF/PNG dışa aktarma Faz 8'de, What-If sayfası Faz 6'da)
- [x] 6 – AI katmanı + Excel
- [x] 7 – Otomasyon + Mail B
- [ ] 8 – GitHub yayını
- [ ] 9 – Genişleme

## Faz 0 kontrol listesi
- [x] Python 3.13.17 (kullanıcı kurulumu) + `.venv` + requirements.txt (sürümler sabitlendi); Python → SQL bağlantısı test edildi
- [x] Klasör iskeleti, CLAUDE.md, PROGRESS.md, .gitignore, mail izin listesi
- [x] Kaggle zip → data/source (açıldı, salt-okunur; Downloads'taki asıl dosya duruyor)
- [x] SQL max server memory = 12288 MB
- [x] Mixed Mode aktif (servis yeniden başlatıldı, IsIntegratedSecurityOnly = 0)
- [x] git init (main) + user.name/user.email (GitHub noreply, repo düzeyinde) + ilk commit
- Not: Baslangic_promtu.txt ve 1._Aşama_Soruları.txt yerel kalır (.git/info/exclude); sonra düzenlenip eklenecek.
- [x] Power BI Desktop 2.159, Excel/Word 16 (Office 2021 / M365) kurulu
- [ ] tools/check_secrets.py + pre-commit hook (ilk public push'tan önce zorunlu)

## Faz 1 notları
- sql/001–007 + 011 çalıştı; ops.schema_version 8 kayıt; tekrar çalıştırma testi geçti. Yedek: backups/ (servis hesabına icacls izni verildi).
- tools/run_sql.ps1: checksum ile atlar, riskli scriptten önce otomatik yedek. Çalıştırma: `powershell -ExecutionPolicy Bypass -File tools
un_sql.ps1`
- config/schema_application.json: 122 sütun + clean tipleri.
- Faz 3 için tip tuzakları: ext_source_2 bilimsel gösterim (43 satır), sayımlar "1.0" biçiminde (FLOAT üzerinden çevir), days_registration ondalıklı (ROUND).
- Kararlar: dim_date'te Unknown satırı yok (Power BI tarih tablosu); yaş bandı 1 = '20-29' ama min 18.

## Faz 2 notları
- Profil: `python -m src.simulation profile` → reports/_evidence/*_profile/. Özet + bulgular: docs/simulation.md.
- Simülasyon: `python -m src.simulation build [--force]` → data/pending (history 151.442 + 12 ay, toplam 307.511 = kaynak). Değerler kaynakla birebir; gün = gerçek haftanın günü.
- Anomaliler doğrulandı: 2026-03 döner kredi payı %16,5 (normal ~%9,3); 2026-08 kredi/mal>1,25 payı %30,5, temerrüt %8,8 (normal ~%8,0).
- 016 çalıştı (fact'e credit_to_goods + bant). pytest 5/5.
- Faz 4/6 notu: 6 aylık örneklem std ile z-skoru gürültüde |z|≈3 üretti (2025-11, 2025-12) → oranlarda binom std önerisi.
- Faz 4 notu: credit_to_goods değerlerinin çoğu tam 1,0 → decile sınırları çakışıyor; bantlama yöntemi Faz 4'te kararlaştırılacak.

## Faz 3 notları
- Komutlar: `python -m src.pipeline release-next | run | status | notify-test` (Mail B Faz 7'de; şimdilik log).
- Akış: ad → hash (SKIPPED) → ön kontrol → [tek transaction: eski yüklemeyi geri al (aynı ad) → raw → 008 clean → (Faz 4 adımları, varsa) → 010 DQ] → arşiv. Hata → tüm veri geri alınır, ops kayıtları kalır, dosya rejected/ + .reason.txt.
- sql/008 ÜRETİLİR: `tools/gen_clean_proc.py` (kaynak config/schema_application.json). Elle düzenleme yok.
- Scriptler `USE [$(DbName)]` kullanır (run_sql -Database ile verilir). SSMS'te açarken: Query → SQLCMD Mode + `:setvar DbName CreditRiskDW`.
- Test DB: `CreditRiskDW_test` (testler her çalışmada boşaltır; conftest CRA_DATABASE ile zorlar). Kurulum: `run_sql.ps1 -Database CreditRiskDW_test -SkipBackup`.
- Ayarlar: config/settings.toml (eşikler: karantina %5, uç gelir 1.000.000, z 2,0 binom).
- pytest 26/26. History yüklendi: load_id=1, 151.442 satır, karantina 0, DQ PASS; sayılar kaynak dosyayla birebir.
- Not: ilk çalıştırmada inbox/.gitkeep işlendi (run_id=2). Kod düzeltildi; kayıt Ahmet onayıyla sql/017 ile silindi (öncesinde yedek).

## Faz 8 notları
- check_secrets: `tools/check_secrets.py` (--staged / --all / --history) + `.githooks` (pre-commit: staged, pre-push: tüm geçmiş). Kurulum: `git config core.hooksPath .githooks`. Testli; e-postalı test commit'i durduruldu.
- README (İngilizce) + docs/architecture.md (Mermaid). GitHub: Ahmet-Turhan/credit-risk-analytics (private), ilk push 2026-11-29.
- 022: vw_pbi_etl_run_log + ai.vw_etl_status'a load_status/is_current; Rows Loaded sadece geçerli yüklemeler (gösterimdeki geri almalar 332.687 gösteriyordu → 307.511). facts: pipeline.rolled_back_runs, pipeline.rows_loaded.
- Power BI: lift 0.00, z 0.0, share %; Overview/Cash vs Revolving yerleşimi. Ekran görüntüleri: docs/images (6 Power BI sayfası pymupdf ile PDF→PNG, 4 slayt PowerPoint COM). PDF bölge ayarı en-US iken alındı (Set-Culture, sonra tr-TR'ye dönüldü; yedek backups/international_backup_20261129.reg).
- pymupdf 1.x (2.x onnxruntime vb. 9 ek paket getiriyordu).
- Bilinen: PNG'lerdeki Z Score tam sayı (biçim düzeltmesi PNG'den sonra yapıldı; sonraki dışa aktarmada 0.0).

## Faz 7 notları
- Mail B: src/common/mail.py – smtp.gmail.com:587 STARTTLS, şifre Credential Manager ("gmail"), gönderen config/mail.local.toml (gitignore). Alıcı SADECE allowlist; liste dışı tek adres → MailRejected, hiç gönderilmez. Ek sınırı 20 MB. send_safe: hata sadece log. Testlerde CRA_MAIL_DISABLED=1 + sahte SMTP (tests/test_mail.py).
- Uyarı maili: FAILED/WARNING/karantina → notify.alert (DQ non-PASS satırlarıyla).
- Haftalık: `python -m src.reporting weekly [--no-send]` – collect → templates/narrative_weekly_en.json (sabit şablon, Claude yok) → xlsx + "Weekly Summary" PDF (verify dahil) → ekli mail.
- Zamanlayıcı: scheduler/register_tasks.ps1 (\CreditRisk\; -Remove ile kaldırma). CRA_MonthlyLoad ayın 1'i 08:00 (release-next + run), CRA_MonthlyAIReview ayın 1'i 10:00 (yeni yükleme yoksa atlar; logs/last_ai_review_load.txt), CRA_WeeklySummary Pzt 09:00. Oturum açıkken çalışır, kaçırılan görev açılışta, uykudan uyandırır. Log: logs/scheduler_<görev>_<zaman>.log; FAILED → Mail B, AI review bitince "OK" bildirimi (yedek yol).
- AI review: `claude -p "/monthly-review ..."` dar izin listesiyle (Read/Write/Edit/Skill, reporting + query.ps1 komutları, Gmail create/get_draft); send/forward/reply/delete yasak. Kabuk komutları Bash kalıplarıyla (PowerShell kalıbı eşleşmedi).
- Gösterim (2026-11-29): yedek → 2026-11 geri alındı (load 13) → görev yeniden yükledi. İlk denemede veri tamam ama sarmalayıcı yanlış FAILED dedi (PS 5.1 stderr) → düzeltildi, load 14 geri alınıp tekrar: görev OK, load_id=15, fact 307.511, triggered_by scheduler:monthly_load. AI review görevi: run 20261129_013524, Gmail taslağı r6252466786365934471 (alıcı/konu get_draft ile doğrulandı, gönderilmedi). Test mailleri (uyarı + ekli haftalık) ulaştı.
- pytest 53/53.

## Faz 4 notları
- sql/009: usp_refresh_dimensions, usp_build_ratio_bands (bir kez; geçmişte ≥ history_min_rows satır yoksa üretmez), usp_build_fact (+ mutabakat THROW). Pipeline bunları her yüklemede çağırır.
- `python -m src.pipeline build-analytics`: fact'e aktarılmamış SUCCESS yüklemeleri işler (history bununla aktarıldı).
- sql/010'a reconciliation_clean_fact eklendi. sql/012: 17 view (analytics.vw_pbi_*). DATA_DICTIONARY.md v1 + kapsam testi.
- Gerçek DB: fact 151.442 = clean; temerrüt 12.167; oran 0,080341. occupation Unknown 47.402 (beklenen).
- Bant bulgusu: lift ≥ 1,25 sadece credit_to_goods'ta (1,20–1,25 → 1,32; >1,25 → 1,51). credit_to_income maks 1,14, annuity_to_income maks 1,11 (history).
- Düzeltme: etl_run_log.default_rate_loaded artık yuvarlıyor (önce kesiyordu: run_id=1'de 0,080340 kayıtlı).
- pytest 30/30.

## Faz 6 notları
- 12 ay yüklendi (load_id 2–13): toplam 307.511 satır / 24.825 temerrüt = kaynak. 2026-08 DQ WARNING (beklenen). Karantina 0.
- 6c: 014 → ai.fn_whatif_policy (tek hesap) + usp + analytics.vw_pbi_whatif_grid; Power BI 6. sayfa What-If (23 tablo, 41 ölçü, 53 görsel).
- 6c: src/reporting narrative (yer tutucu doldurma + elle sayı lint), build_pptx (10 slayt, yerel grafikler, kaynak notu), build_docx (+PDF, Word), labels EN/TR, pp birimi. İlk run 20261128_231927: anlatı Claude, kök neden kanıtı reports/_evidence/*anomaly_root_cause. Slaytlar PNG'ye aktarılıp gözle kontrol edildi.
- 6c: .claude/skills: monthly-review, kpi-summary, segment-risk, anomaly-check, what-if, pipeline-status, report-tr, report-mail. Gmail TASLAĞI oluşturuldu (3 ek: PDF, PPTX, XLSX), gönderilmedi. pytest 47/47.
- Ahmet incelemesi sonrası: What-If eğri grafikleri sınır filtresinden etkilenmez (page.json visualInteractions NoFilter); pptx grafik etiketleri Python'da metin (nokta, 2 ondalık), eksen '0%' veya gizli → tablolarla tutarlı; docx/PDF'te ondalık virgül yok (tarandı).
- 2026-11-29: Faz 6 kapandı. Hatalı iki Gmail taslağı (Ahmet onayıyla) silindi; dosya yollarını yazan tek taslak oluşturuldu ve get_draft ile doğrulandı. Türkçe rapor şimdilik istenmedi.
- Gmail eki: Gmail bağlantısı dosya referansı eklerini sessizce düşürüyor (2 deneme, get_draft ile doğrulandı). Taslaklar ek içermiyor. Ekli gönderim → Mail B (Faz 7).
- Bilinen: Power BI tablo/eksen ondalık ayırıcıları Windows bölgesel ayarını izler.
- 6b tamam: src/reporting – `collect` (ai.* → reports/<run_id>/facts.json; 270 olgu, 9 tablo, her olguda kaynak view + sorgu + run_id), `build --xlsx` (10 sayfa, Excel Tablosu, formülsüz; geçici dosya → verify → son dosya), `verify <dosya>`. verify: sayısal hücre facts değerine eşit, metindeki her sayı belirteci facts gösterimi (EN/TR) veya yöntem sabiti olmalı; formül yasak. Değiştirilmiş sayı/uydurma metin/formül testlerle yakalanıyor. pytest 45/45.
- 6a tamam: sql/013 (9 ai view), 014 ai.usp_whatif_policy (+ credit_to_goods sınırı), 015 ai_reader rolü (SELECT ai + EXECUTE what-if).
- claude_reader: şifre tools/set_secret.py --generate ile üretildi, sadece Credential Manager'da (servis credit-risk-analytics/claude_reader); login tools/create_reader_login.py (şifre parametreyle, dosyada yok). Sunucu rolü yok.
- Analiz: `tools\query.ps1 "SELECT ..." [-Save konu]` → en fazla 200 satır; -Save → reports/_evidence/. Negatif test: clean/analytics/raw okuma ve yazma reddediliyor. pytest 35/35.
- İlk what-if: credit_to_goods > 1,25 red → onay %86,4, temerrüt %8,07 → %7,43, temerrütlerin %20,5'i önlenir.
- sql/021 (D-029): analytics.anomaly_monthly + usp_build_anomaly_monthly (işaretli aylar referans dışı); 010 z-skorunu buradan okur; anomali view'ları 019'dan 021'e taşındı. İşaretler: 2026-03 revolving (z 29), 2026-08 high ctg (z 68) + default (z 4,3) + 2 karışım yan etkisi. Yankı yok. pytest 31/31.

## Faz 5 notları
- PBIP ÜRETİLİR: `tools/build_pbip.py` (view sütunları DB'den, renkler templates/theme.json). Power BI Desktop KAPALIYKEN çalıştır. İskelet Desktop'ın kendisiyle oluşturuldu (şema sürümleri/temel tema oradan).
- Model: 22 tablo, 14 ilişki, 33 ölçü (_Measures: Core/Ratios/DQ/Display/Format). Model kültürü en-US; önbellek (.pbi/cache.abf) dil değişince silinmeli (Desktop "Kültür yalnızca nesne oluşmadan değişir" hatası).
- Tablo/etiket sayı ayırıcıları görüntüleyenin ayarını izler (büyük olasılıkla Windows bölgesel biçimi; doğrulanmadı). Kartlar FORMAT(..., "en-US") metin ölçüleri → her yerde İngilizce.
- sql/019: vw_pbi_anomaly_monthly/flags (binom z, işaret |z|>3), segment_risk (+display_rank), top_segments, ratio_threshold. Yes/No metin bayrakları. sql/020: rapora düşen mesajlar İngilizce (kod + eski kayıtlar).
- Tasarım: palet dataviz doğrulayıcısından geçti; oran eksenleri 0'dan + dönem ortalaması kesikli; küçük örneklem gri + sonda (D-007).
- Ahmet testi: rapor açılıyor, KPI'lar SQL ile birebir (151,442 / 8.03% / 12,167).

## Karar kaydı
Tam liste ve gerekçeler: docs/PLAN.md Bölüm 2.

| No | Tarih | Karar (kısa) |
|---|---|---|
| D-001 | 2026-11-28 | Home Credit verisi; ilk faz application_train |
| D-002 | 2026-11-28 | Proje: Documents\Projeler\credit-risk-analytics |
| D-003 | 2026-11-28 | Instance localhost (MSSQLSERVER); MSSQLSERVER01 Manual; SQLEXPRESS dokunulmaz |
| D-004 | 2026-11-28 | CreditRiskDW, Latin1 UTF-8, SIMPLE; RAM 12 GB |
| D-005 | 2026-11-28 | Katmanlar raw/clean/analytics/ops/ai |
| D-006 | 2026-11-28 | Tek doğruluk kaynağı: hesap SQL'de |
| D-007 | 2026-11-28 | Metrik sözlüğü, min. grup 1.000, eşik lift ≥ 1,25 |
| D-008 | 2026-11-28 | Simülasyon 24 ay (2024-12…2026-11), seed 42, anomaliler 2026-03 / 2026-08 |
| D-009 | 2026-11-28 | Yeni aylarda TARGET var (basitleştirme) |
| D-010 | 2026-11-28 | DQ: kritik kurallar; 5.000–25.000 satır; karantina > %5 → FAILED |
| D-011 | 2026-11-28 | Idempotency: hash + yükleme bazlı geri alma |
| D-012 | 2026-11-28 | Power BI Desktop, Import, PBIP, 5+1 sayfa, tema Navy & Amber |
| D-013 | 2026-11-28 | sqlcmd + claude_reader (Mixed Mode) |
| D-014 | 2026-11-28 | Sayılar facts.json'dan, verify_numbers |
| D-015 | 2026-11-28 | Mail A (Gmail taslak, gönderim onaylı) + Mail B (Python, uyarı/sabit rapor) |
| D-016 | 2026-11-28 | Görev Zamanlayıcı; AI raporları `claude -p` (taslak) |
| D-017 | 2026-11-28 | Dil: teknik EN, yorum TR, rapor EN (+TR) |
| D-018 | 2026-11-28 | GitHub Ahmet-Turhan; private → public |
| D-019 | 2026-11-28 | Korunan özelliklerle öneri yok |
| D-020 | 2026-11-28 | Oran bantları ilk 12 aydan sabit |
| D-021 | 2026-11-28 | AI view'ları ayrı `ai` şeması |
| D-022 | 2026-11-28 | Git e-postası GitHub noreply; gh kurulmaz |
| D-023 | 2026-11-28 | Üçüncü oran credit_to_goods (script 016) |
| D-024 | 2026-11-28 | 2026-08 anomalisi: credit_to_goods > 1,25 yoğunlaşması |
| D-025 | 2026-11-28 | credit_to_goods sabit iş bantları (5 + Unknown) |
| D-026 | 2026-11-28 | Anomali/DQ z-skoru: binom standart hatası |
| D-027 | 2026-11-28 | Power BI PBIP koddan üretilir (build_pbip.py); kartlar dil bağımsız metin ölçüsü |
| D-028 | 2026-11-28 | Anomali görüntü işareti |z|>3 (DQ uyarısı 2 kalır) |
| D-029 | 2026-11-28 | Anomali referansı işaretli ayları dışlar (tablo + yordam) |
| D-030 | 2026-11-28 | claude_reader şifresi araçla rastgele üretilir (kimse görmez); what-if'e credit_to_goods sınırı eklendi |
| D-031 | 2026-11-29 | Mail A (Gmail bağlantısı) ek taşıyamıyor → taslak sadece metin + dosya yolu; ekli raporlar Mail B (Python) |

## Açık riskler / sorular
- PBIP önizleme ayarı (Faz 5)
- `claude -p` + Gmail bağlantısı (Faz 7)

## Oturum notları
- 2026-11-29: Zamanlanmış /monthly-review (claude -p) çalıştı. run_id 20261129_013524 (dönem 2024-12..2026-11). 2026-11 anomali değil. İşaretli: 2026-03 (revolving payı ↑, kredi/mal >1.25 payı ↓ – karışım yan etkisi), 2026-08 (temerrüt + kredi/mal >1.25 payı ↑, revolving ↓ – karışım; bant içi oran artmadı). ETL: 0 FAILED, 1 WARNING (2026-08). Çıktılar verify geçti, PNG kontrolü atlandı. Gmail TASLAĞI r6252466786365934471 (ek yok, gönderilmedi). Not: `PowerShell(.venv\...python.exe -m src.reporting *)` izni eşleşmedi → Bash biçimi kullanıldı.
- 2026-11-29: Faz 6 tamamlandı (ai katmanı, what-if, claude_reader, facts/verify, xlsx/pptx/docx/PDF, skills, Gmail taslağı).
- 2026-11-28: Faz 5 tamamlandı (PBIP üretici, 5 sayfa, 019/020, İngilizce mesajlar).
- 2026-11-28: Faz 4 tamamlandı (009, 012, DATA_DICTIONARY, fact dolduruldu).
- 2026-11-28: Faz 3 tamamlandı (common, pipeline, 008/010, test DB, history yüklendi).
- 2026-11-28: Faz 2 tamamlandı (profil, simülasyon, docs/simulation.md, 016).
- 2026-11-28: Faz 1 tamamlandı (DB, şemalar, tablolar, rollback yordamı, run_sql/backup araçları).
- 2026-11-28: Planlama tamamlandı ve onaylandı. Gmail gönderme onay ayarı (~/.claude/settings.json) yapıldı, test taslağı oluşturuldu. MSSQLSERVER01 Manual + durduruldu. Faz 0 başladı.
