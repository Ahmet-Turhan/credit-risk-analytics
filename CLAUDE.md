# Credit Risk Analytics – Proje Kuralları
Genel kurallar: ../CLAUDE.md (tekrar edilmez). Tam plan: docs/PLAN.md · Durum: PROGRESS.md

## Amaç
Home Credit verisiyle AI destekli kredi riski analizi: Python → SQL Server (raw → clean → analytics/ai) → Power BI + Excel → Claude (yorum, anomali, what-if → pptx/docx/xlsx → Gmail taslağı). Portföy projesi; Ahmet her adımı anlayabilmeli.

## Çalışma şekli
- Ben hazırlarım, Ahmet onaylar. Her kodu açıklama; sadece karar/seçenek, Ahmet'in yapacağı iş (numaralı adımlar), hata/risk ve mülakat kavramlarında (tek cümle) kısa açıkla.
- Kurulum, silme, çok dosya değişikliği ve gerçek mail gönderimi öncesi onay al (önceden toplu onay verilmediyse).

## Ortam
- SQL Server: `localhost` (MSSQLSERVER, 2025 Enterprise Developer). `MSSQLSERVER01` ve `SQLEXPRESS` KULLANILMAZ.
- DB: `CreditRiskDW` (Latin1_General_100_CI_AS_SC_UTF8, SIMPLE). Sunucu collation'ı Turkish_CI_AS → geçici tablolarda `COLLATE DATABASE_DEFAULT`.
- Python: sadece `.venv\Scripts\python.exe` (Windows'un `python` kısayolu sahte). Paket eklemek = onay + requirements.txt.

## Katmanlar ve tek doğruluk kaynağı
- raw (birebir kopya, sadece INSERT) → clean (tipli) → analytics (fact/dim) → ai (Claude/Excel view'ları) · ops (izleme).
- Hesaplar SQL'de. Power BI: oranlar `DIVIDE(SUM, SUM)`, oran ortalaması YASAK. Excel: formülsüz snapshot. Python: iş hesabı yapmaz.
- Oran bantları `analytics.ref_ratio_band`'da sabit (ilk 12 ay); yeniden hesaplama yok.
- Yan tablolar ana tabloya önce `GROUP BY sk_id_curr` ile özetlenip bağlanır; her JOIN'den sonra satır sayısı kontrol edilir.

## SQL güvenliği
- Analiz/sorgu: SADECE `tools/query.ps1` (claude_reader, yalnız `ai` şeması). Ham/clean tabloyu bağlama çekme.
- Değişiklik: SADECE `sql/NNN_*.sql` + `tools/run_sql.ps1`, onaylı. Silme/değişiklik içeren scriptten önce `tools/backup_db.ps1`.
- Scriptler tekrar çalıştırılabilir (`IF NOT EXISTS`, `CREATE OR ALTER`).

## İsimlendirme
- snake_case, küçük harf, İngilizce. Ön ekler: `fact_`, `dim_`, `ref_`, `vw_`, `usp_`. Scriptler `NNN_aciklama.sql`.
- Kod yorumları Türkçe.

## Sıfır halüsinasyon
- Rapor/sunumdaki her sayı `facts.json`'dan gelir; metinde `{fact_id}` yer tutucusu kullan, sayı yazma.
- Çıktıdan önce `verify_numbers` geçmeli. Her slayt/sayfada kaynak: view · dönem · run_id.
- Ad-hoc analiz sorguları `reports/_evidence/` altına kaydedilir. Emin olunmayan yorum "hypothesis" olarak işaretlenir.

## Analiz kuralları
- Metrik tanımları: DATA_DICTIONARY.md (ve docs/PLAN.md Bölüm 5). Min. grup 1.000 başvuru.
- Cinsiyet/aile durumu sadece tanımlayıcı; öneride KULLANILMAZ.
- Simüle edilmiş tarihler ve yerleştirilmiş anomaliler (docs/simulation.md) raporda belirtilir.

## Mail
- Alıcılar SADECE `config/mail_allowlist.local.txt` içindeki adresler. Liste dışına gönderim yok.
- Gmail bağlantısı: taslak serbest, gönderme her seferinde onay. Python mail: sadece uyarı + sabit şablonlu raporlar.

## Gizli bilgi ve lisans
- Şifreler sadece Windows Credential Manager'da. Koda, .env'e, config'e, sohbete yazılmaz.
- data/, reports/, logs/, backups/, *.pbix, PBIP veri önbelleği GitHub'a gitmez. Commit öncesi check_secrets çalışır.
- Kaggle verisi yeniden paylaşılamaz; README'de indirme linki verilir.

## Çıktılar
- Raporlar İngilizce (`--lang tr` ile Türkçe), tema `templates/theme.json` (Navy & Amber).

## İlerleme
- Her oturum sonunda PROGRESS.md güncellenir (durum, karar, sıradaki adım).
