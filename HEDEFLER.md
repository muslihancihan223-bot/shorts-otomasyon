# Kanal hedefleri (başlangıç: 6 Kasım 2026)

Kısıt: 0 TL bütçe — ücretsiz Gemini, ücretsiz GitHub Actions, Pexels. Haftalık analiz bu dosyayı okur ve "İlerleme" bölümüne bir satır ekler.

## Başlangıç
| Kanal | Abone | Toplam izlenme | Video |
|---|---|---|---|
| Cihan Muslihan (tr) | 35 | 37.479 | 77 (29'u liste dışı) |
| Odd Origins (en) | 0 | 0 | 0 |

## 30 gün (6 Aralık 2026)
- Hiç kaçmayan yayın: tr 30, en 60 video (en az %90'ı zamanında)
- Ortalama izleme yüzdesi her iki kanalda %70+
- Odd Origins: 100 abone, en az 1 video 10.000+ izlenme
- Cihan Muslihan: 100 abone, son 30 günün video başı ortalaması 500+ izlenme

## 90 gün (6 Şubat 2027)
- Odd Origins: 1.000 abone
- Cihan Muslihan: 500 abone, video başı ortalama 1.000+ izlenme
- Her kanalda en iyi giden 2-3 konu alanı veriyle belirlenmiş ve üretim onlara kaydırılmış olsun

## Haftalık uzun video (Cihan Muslihan)
- Format: "Uyumadan Önce Dinle": 20-30 dk sakin, bölümlü mitoloji anlatımı, Cumartesi 21:00 (make_long.py, long.yml).
- Konu: son 14 günün en çok izlenen Short'u. Uzun video yayınlanınca o Short'a Studio'dan "İlgili video" olarak bağlanır (API yapamıyor, Cihan yapar).
- Başlangıç verisi: eski 7-9 dk'lık uzun videolarda ortalama izlenme 1,5-2,5 dk (%18-35). Ölçüt: ortalama izlenme süresi ve toplam izlenme saati.
- 30 gün hedefi: 4 uzun video, video başı ortalama izlenme süresi 4 dk+.

## Yönetim rutini (Claude)
- **Her gün:** yayınlar zamanında çıktı mı, hata var mı (21:17 teknik kontrol). Kaçan yayın aynı gün telafi edilir.
- **Her pazar:** haftalık rapor. İlk 48 saatte ortalamanın 2 katını geçen konular "kazanan" sayılır; sonraki haftanın üretimi o alanlara kaydırılır.
- **Kazanan konular kanallar arasında taşınır:** bir kanalda tutan konu diğer kanalın diline uyarlanıp yeniden üretilir (state dosyalarındaki `oncelikli` listesi).
- **Başlık testi:** 48 saatte izleme oranı %50'nin altında kalan videonun başlığı bir kez değiştirilir, sonuç not edilir.
- **Temizlik:** kanal kimliğine uymayan (dil/konu) videolar silinmez, liste dışına alınır.
- **Cihan'dan istenenler (API yapamıyor):** uzun videoyu Short'lara "İlgili video" olarak bağlamak, profil resmi.

## Para kazanma (asıl hedef)
Eşikler (Tubefilter, 10 Ağustos 2026): 1 Şubat 2027'den itibaren yeni başvurularda YPP için 1.000 abone + 365 günde 8.000 saat uzun video izlenmesi ya da 90 günde 20 milyon Shorts izlenmesi (öncesinde 4.000 saat / 10 milyon). Fan desteği eşiği değişmiyor: 500 abone + 3.000 saat ya da 3 milyon Shorts izlenmesi.
- Strateji: Shorts vitrin (abone ve keşif), haftalık uzun videolar motor (biriken izlenme saati). Shorts izlenme saati YPP'de sayılmaz; 20M Shorts yolu bu ölçekte gerçekçi değil.
- İlk ara hedef: Cihan Muslihan'da fan desteği (500 abone + 3.000 saat).
- Her pazar raporunda `kanal.py rapor` çıktısındaki "Para kazanma takibi" bölümü okunur: abone, uzun video izlenme saati (365 gün), uzun videonun toplam saatteki payı, 90 günlük Shorts izlenmesi.
- Başlangıç (8 Kasım 2026, Analytics 2-3 gün gecikmeli): tr 36 abone, uzun video 5,3 saat, uzun payı %12; en 0 abone, 0 saat.

## Kurallar
- Hız için doğruluktan ödün yok: kaynak kontrolü ve dil denetimi gevşetilmez, tıklama tuzağı yok.
- Her hafta en fazla bir büyük değişiklik denenir ki etkisi ölçülebilsin.

## İlerleme
| Tarih | tr abone | tr ort. izlenme | en abone | en ort. izlenme | Not |
|---|---|---|---|---|---|
| 2026-11-06 | 35 | - | 0 | - | Başlangıç, iki kanal otomasyonu kuruldu |
| 2026-11-07 | 34 | - | 0 | - | Bulgu: tr kanalda son 28 günün ~%80 izlenmesi İngilizce Kola Short'undan (857 izl., %66,5 izleme oranı, çoğu ABD). Haftanın değişikliği: Kola, Greek fire, Today show Odd Origins için öncelikli yeniden üretim |
| 2026-11-08 | 35 | 503 (2 Short, ≤38 sa) | 0 | 248 (4 Short, ≤49 sa) | Veri yetersiz (en 4, tr 2 yeni Short; yeni videolar için Analytics henüz boş) → büyük değişiklik, öncelikli ekleme ve başlık değişikliği yok. 7 Kasım değişikliğinin ilk sinyali (Fliki motoruyla aynı anda başladığı için karışık): Greek fire 265 izl./6,5 sa, 11 beğeni (kanal ort. üstü); Kola 31 izl./13,5 sa (zayıf); Today 8 Kasım 18:00 UTC'de yayında, ölçülmedi. 48 sa sonra bakılacak adaylar: Diogenes (tr, 638 izl./14,5 sa) → en'e taşıma adayı; Socotra (en, 19 izl./30 sa) → başlık testi adayı. Gözlem: iki kanalda ~1.900 yeni izlenme, 0 net abone |
| 2026-11-08 (gece) | 35 | - | 0 | - | Haftanın değişikliği: abone sorunu (~3.000 izlenme, 0 net abone) için her Short sonuna sabit seri kapanışı (tr: "Yarın başka bir kayıp efsane, kaçırma." / en: "Tomorrow, another odd origin. Don't miss it."). Ölçüt: 1.000 izlenme başına kazanılan abone, önceki hafta ~0 |
| 2026-11-15 | 37 | 297 (6 Short, 8-13 Kas; medyan 104) | 5 | 314 (11 Short, 7-14 Kas; medyan 85) | Yayın: en 15/18 slot (%83, hedef %90; 10, 13, 14 Kas 01:00 boş kaldı), tr 11/11. Kazananlar: en Corpse wax 1.284 (<37 sa) ve Terracotta 1.245; tr Anubis 1.331. 8 Kasım seri kapanışı sonucu: kapanışlı videolarda 1.000 izl. başına abone en ~6,8 / tr ~3,4, kapanışsızlarda en ~0,4 / tr ~0,75 (küçük örneklem, 4 abone) → kalıyor. 7 Kasım öncelikli üretimi: Greek fire 313 (kanal ort. düzeyi), Kola 66 ve Today 12 (zayıf) → tr'deki İngilizce kazananlar en'e kendiliğinden taşınmıyor. Haftanın değişikliği: en kategorilerinden "classic literature" çıkarıldı (bu alandan 3 Short: Chained library 39, Action Park 43, Frankenstein 50). Ölçüt: 22 Kas'ta en medyan izlenme (şimdi 85); dry run konu seçimi ve denetimden geçti, ücretsiz motorla çizim 30 dk sınırını aştığı için önizleme karesi çıkmadı. Öncelikli: en ← Anubis, Diogenes (tr'de 1.331 / 1.216); tr ← Terracotta Army (en'de 1.245). Başlık testi (%50 altı izleme oranı): Action Park "The Deadliest Amusement Park in History" → "Why Locals Renamed This Park "Traction Park"" (43 izl., %42); Today "How The Today Show Invented Morning Television" → "Morning TV Didn't Exist Before This 1952 Show" (12 izl., %22); Scylla "Mitolojinin En Korkunç Canavarı: Scylla" → "Güzel Bir Periyken Denizcilerin Kâbusuna Dönüşen Scylla" (39 izl., %28) |
| 2026-11-19 | 42 | - | 16 | - | Sorun: uzun videolar izlenmiyor (en 2 uzun video toplam 14 izl.; trafik %95 Shorts akışı, uzun videoya geçiş yok). Değişiklik: her kanala herkese açık uyku oynatma listesi (tr "Uyumadan Önce Dinle | Mitoloji ve Tarih Uyku Hikâyeleri", en "Calm History for Sleep | Odd Origins Bedtime Stories"); yeni uzun videolar otomatik eklenir. Cihan elle: kazanan Short'lara "İlgili video" bağlantısı (Studio masaüstü). Ölçüt: 26 Kas'ta uzun video izlenme saati (tr 7,9 sa / en 0,7 sa, 365 gün) |
| 2026-11-19 (öğlen) | - | - | - | - | YouTube "inauthentic content" (seri üretim) riskine karşı, Cihan onayıyla: (1) Short formatları sırayla değişiyor (story / assumption / three / mystery, state'te `format`), (2) her senaryoya kaynağa yeni bilgi eklemeyen tek satırlık yorum, (3) yayına giren Short'a kanal hesabından soru yorumu, (4) yeni yüklemelerde `containsSyntheticMedia=true`. Not: aynı hafta birden fazla değişiklik oldu; 26 Kas ölçümünde format bazlı medyan izlenme ve 1.000 izlenme başına yorum/abone ayrı ayrı okunacak. Sıradaki: Cihan'ın sesi klonlanıp tr kanalında kullanılacak |
| 2026-11-22 | 43 | 473 (7 Short, 15-21 Kas; medyan 204) | 21 | 582 (14 Short, 15-21 Kas; medyan 526) | Haftalık: en +16 abone (5→21), tr +6 (37→43). Yayın: en 14/14, tr 7/7 (6 Kas'tan beri en 29/32 ≈ %91, tr %100). Ort. izleme oranı (14 gün, Shorts medyanı): en %70, tr %67. Kazananlar: en yok (2× eşiği ~1.160; en iyi Baghdad Battery 1.065, Anubis 1.036, Brine pool 1.001); tr Sokrates 1.246 ve Osiris 1.228. 15 Kas değişikliği ("classic literature" çıkarıldı) sonucu: en medyan 85 → 526; bu alandan yeni video yok, ama 19 Kas'tan beri format rotasyonu da devrede olduğundan etki karışık. 15 Kas öncelikli üretimi: en Anubis 1.036 (%118 izleme oranı, kanal ort. ~1,8×) başarılı, en Diogenes 407 (ort. altı), tr Terracotta 13 (~39 sa, zayıf) → Mısır mitolojisi tr→en taşınıyor; filozoflar ve en'in arkeoloji/gizem konuları taşınmıyor. Çıkarım: tr'de tanınmış isim + soru/üstünlük kancası kazanıyor (Anubis, Osiris, Sokrates, Diogenes, Pythagoras 569), az bilinen adlar kaybediyor (Thoth 30, Yuxa 30, Nyx 53, Pazuzu 22); en'de somut antik nesne/yer + "mystery/secret" kancası kazanıyor, ses/müzik ve doğa merakları (Theremin 159, Talking drum 166, Sailing stones 177, Echolocation 80) zayıf. Büyük değişiklik YOK: 19 Kas'ta zaten 5 değişiklik yapıldı, ölçümleri 26 Kas'ta; karışmasın. Öncelikli: en ← Osiris (tr'de 1.228). Başlık testi: Thoth "Mısır Bilgelik Tanrısı Thoth ve Mabedinin Sonu" → "Tanrı Thoth’un Tapınağı Bir Şeker Fabrikasına Temel Oldu" (30 izl./5 gün; senaryodaki ve kaynaktaki bilgi). Gelecek hafta adayı: tr'ye "ancient philosophers" kategorisi (3/3 ort. üstü). Dikkat: tr 22 Kas Short'u konu "Salur Kazan" iken genel "Turkic mythology" maddesinden dağınık senaryo üretti |
| 2026-11-23 | - | - | - | - | Cihan isteği (haftalık analiz dışı): Odd Origins kategorilerine "inanılmaz ama gerçek" konsepti eklendi ("unbelievable but true facts", "mind-blowing scale comparisons in nature and space"). Öncelikli: en ← Lunar distance (gezegenlerin Dünya–Ay arasına sığması örneği). 30 Kas ölçümünde bu alandan gelen Short'lar ayrı okunacak |
| 2026-11-25 | - | - | - | - | Cihan onayıyla format rotasyonu ve senaryodaki yorum cümlesi KALDIRILDI (19 Kas öncesi tek hikâye kalıbına dönüldü). Gerekçe: formatlı Short'lar (en 20 Kas+, tr 21 Kas+) izlenmede en ~900 → ~200, tr 570-1.250 → 5-96; izleme oranı en ~%77 → ~%55. Gemini değil: Claude kredisi bittiğinden beri senaryoları zaten Gemini yazıyordu. Soru yorumu ve containsSyntheticMedia değişmedi. Kuyruktaki formatlı videolar (en Chand Baori, Kiki-Bouba, VOR; tr Sirenler) yayına girecek; yeni senaryolar eski kalıpla. 28-29 Kas'ta eski kalıplı ilk Short'lar formatlılarla karşılaştırılacak |
| 2026-11-29 | 45 | 231 (7 Short, 22-28 Kas; medyan 76) | 29 | 238 (14 Short, 22-28 Kas; medyan 68) | Haftalık: en +8 abone (21→29, toplam 16.477 izl.), tr +2 (43→45, toplam 44.589). Yayın: en 14/14, tr 7/7. Ort. izleme oranı (bu haftanın Analytics'i gelen Short'ları, medyan): en ~%52, tr ~%44 → %70 hedefinin altında. Kazananlar (2× ort.): en Chand Baori 1.086 (mystery) ve Surtsey 945 (<37 sa, three); tr Dido/Kartaca 1.195 (<38 sa, assumption). En zayıf: en Seabrook 1 (13 sa), Door to Hell 10, Lunar distance 12 (%21); tr Truva Atı 0 (3,5 gün, dağıtım almamış gibi), Ploutonion 6, Sirenler 16. 25 Kas değişikliği (format rotasyonu kaldırıldı): henüz ölçülemez, eski kalıplı Short'ların hepsi <48 sa (en Lençóis 63/30 sa, Seabrook 1/13 sa, Deep scattering 278/6 sa; tr Daedalus 226/14 sa); ayrıca bu haftanın 3 kazananı da formatlı videolar → 25 Kas'taki "format çöktü" yargısı aceleci olabilir, 6 Ara'da 48 sa verisiyle karşılaştırılacak. 23 Kas "inanılmaz ama gerçek": öncelikli Lunar distance 12 izl. (zayıf); diğer Short'ların kategorisi state'te kayıtlı değil, ayrı okunamadı. 19 Kas uyku listesi: uzun video saati tr 7,9 → 16,6, en 0,7 → 1,1 (365 gün). Çıkarım: en'de somut, görsel olarak çarpıcı yer/yapı + paradoks başlık kazanıyor ("Upside Down Palace of Steps", "Brand New Island Appeared Out of Nowhere", Kailasa 569); soyut algı/bilim ve astronomi ölçüleri kaybediyor (VOR 33, Kiki-Bouba 25, Chariklo 42, Lunar 12). tr'de somut çelişkili imge kazanıyor (öküz derisiyle şehir), genel başlıklar ("Gerçeği", "Gizli Katmanları", "En Tehlikeli Kadınları") kaybediyor. Büyük değişiklik YOK: 25 Kas değişikliği ölçülmeden yeni değişiklik etkiyi karıştırır. Öncelikli: en ← Dido (tr'de 1.195; tr→en taşınan tanınmış mit kalıbı, Anubis gibi). Chand Baori/Surtsey tr'ye taşınmadı (en arkeoloji/doğa konuları tr'de tutmuyor: Terracotta 18). Başlık testi: Truva Atı "Truva Atı Gerçeği" → "On Yıllık Kuşatmayı Bitiren Tahta At: Truva Atı" (0 izl.); Sirenler "Mitolojinin En Tehlikeli Kadınları: Sirenler" → "Odysseus Kendini Neden Geminin Direğine Bağlattı? Sirenler" (16 izl.). Gelecek hafta adayı: en'de soyut algı/nörobilim konularını azaltmak. Not: tr Truva Atı soru yorumu "SizTruva..." yazım hatasıyla gitti |
