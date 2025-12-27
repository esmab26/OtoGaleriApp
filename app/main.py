import sys
import os
import pymongo
import hashlib  
from PyQt5.QtWidgets import QApplication, QWidget, QMessageBox, QStackedWidget, QMainWindow, QLabel, QPushButton,QTableWidgetItem ,QListWidgetItem
from PyQt5 import uic
from PyQt5.QtCore import pyqtSignal, Qt, QPropertyAnimation, QRect ,QDate, QTime, Qt
from PyQt5.QtGui import QPixmap
from PyQt5 import uic
from PyQt5.QtWidgets import QWidget, QMessageBox
import os
import re
from bson import ObjectId
from dotenv import load_dotenv
from pathlib import Path
from pymongo import MongoClient

# Veritababini bağlama kısmı
KART_GENISLIK = 260
BOSLUK = 20

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

# 🔹 Ortam değişkenleri
MONGO_URI = os.getenv("MONGO_URI")
DB_NAME = os.getenv("DB_NAME")

COLLECTION_ARACLAR = os.getenv("COLLECTION_ARACLAR")
COLLECTION_KULLANICILAR = os.getenv("COLLECTION_KULLANICILAR")
COLLECTION_RANDEVULAR = os.getenv("COLLECTION_RANDEVULAR")

# 🔹 MongoDB bağlantısı
client = MongoClient(MONGO_URI)
db = client[DB_NAME]

# 🔹 Koleksiyonlar
araclar_col = db[COLLECTION_ARACLAR]
kullanicilar_col = db[COLLECTION_KULLANICILAR]
randevular_col = db[COLLECTION_RANDEVULAR]

print("MongoDB baglantisi basarili")

def get_mongo_db():
    try:
        client = pymongo.MongoClient(MONGO_URI)
        return client[DB_NAME]
    except Exception as e:
        print("Mongo baglanti hatasi:", e)
        return None

def hash_sifre(sifre):
    return hashlib.sha256(sifre.encode()).hexdigest()

def show_message(title, message, icon=QMessageBox.Information):
    msg = QMessageBox()
    msg.setIcon(icon)
    msg.setText(message)
    msg.setWindowTitle(title)
    msg.exec_()

# ARAÇ KARTLARİ
class AracKart(QWidget):
    signal_card_clicked = pyqtSignal(dict)

    def __init__(self, arac_data, parent=None):
        super().__init__(parent)
        self.arac_data = arac_data
        self.setFixedWidth(KART_GENISLIK)

        try:
            uic.loadUi("arac_karti.ui", self)
        except Exception as e:
            print("Kart UI Hatası:", e)
            return

        marka = arac_data.get('marka', 'Bilinmiyor')
        model = arac_data.get('model', 'Bilinmiyor')
        self.baslik_lbl.setText(f"{marka} {model}")

        fiyat = arac_data.get('fiyat', 0)
        self.fiyat_lbl.setText(f"{fiyat:,} TL".replace(",", "."))

        ham_yol = arac_data.get('resim')
        resim_yolu = os.path.normpath(ham_yol) if ham_yol else None

        if resim_yolu and os.path.exists(resim_yolu):
            self.resim_lbl.setPixmap(QPixmap(resim_yolu).scaled(
                self.resim_lbl.size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation
            ))
        else:
            self.resim_lbl.setText("RESİM YOooooK")
            self.resim_lbl.setStyleSheet("background-color: #333; color: white;") #zorla ayarladım

        if hasattr(self, 'sol_panel'):
            self.renkli_isik = QLabel(self.sol_panel)
            self.renkli_isik.resize(300, 150)
            self.renkli_isik.setStyleSheet("background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #B86078, stop:0.5 #EF5350, stop:1 #E08E79); border-radius: 10px;")
            self.renkli_isik.show()
            self.renkli_isik.lower()
            
            self.anim = QPropertyAnimation(self.renkli_isik, b"geometry")
            self.anim.setDuration(2200)
            self.anim.setLoopCount(-1)
            self.anim.setStartValue(QRect(-300, 0, 300, 150))
            self.anim.setEndValue(QRect(self.sol_panel.width() + 300, 0, 300, 150))
            self.anim.start()

    def mousePressEvent(self, event): #üstüne tıklayınca algılaması için mouse event kullandım
        if event.button() == Qt.LeftButton:
            self.signal_card_clicked.emit(self.arac_data) #hangi karta sol tık ile tıkladıysam onun bilgilerini çekiyor
        super().mousePressEvent(event)

# ANA EKRAN
class Ana_Ekran(QMainWindow):
    signal_switch_window = pyqtSignal(int)
    signal_show_details = pyqtSignal(dict)
    signal_cikis_yap = pyqtSignal()
    signal_randevularim_git = pyqtSignal() # Randevularım ekranı için yeni sinyal

    def __init__(self, arac_verileri):
        super().__init__()
        try: 
            uic.loadUi("ana_ekran.ui", self)
        except Exception as e:
            print("UI Yükleme Hatası:", e)
        
        self.setWindowTitle("Hayalinizdeki Aracı Bulun")
        self.arac_verileri = arac_verileri
        self.current_list = arac_verileri

        # --- XML'DEKİ BUTONLARI BUL VE HAZIRLA ---
        # Giriş/Kayıt butonları (Başlangıçta görünecek)
        self.btn_giris = self.findChild(QPushButton, "giris_yap_btn")
        self.btn_kayit = self.findChild(QPushButton, "kayit_ol_btn")
        
        # Randevularım/Çıkış butonları (XML'e yeni eklediğimiz isimler)
        self.btn_randevu = self.findChild(QPushButton, "randevularim_btn")
        self.btn_cikis = self.findChild(QPushButton, "btn_cikis_ui")
        
        # Kullanıcı mesaj etiketi
        self.lbl_kullanici = self.findChild(QLabel, "lbl_kullanici_mesaj")

        # Başlangıç durumu: Sadece Giriş/Kayıt açık
        if self.btn_randevu: self.btn_randevu.hide()
        if self.btn_cikis: self.btn_cikis.hide()

        self.setup_baglantilar()
        self.load_arac_kartlari(self.arac_verileri)

    def setup_baglantilar(self):
        # Filtre Paneli Kontrolü
        if hasattr(self, 'filtre_icerik_frame'): 
            self.filtre_icerik_frame.hide()
            if hasattr(self, 'filtre_ac_kapa_btn'):
                self.filtre_ac_kapa_btn.clicked.connect(lambda: self.filtre_icerik_frame.setVisible(not self.filtre_icerik_frame.isVisible()))

        # Buton Sinyalleri
        if self.btn_giris: self.btn_giris.clicked.connect(lambda: self.signal_switch_window.emit(0))
        if self.btn_kayit: self.btn_kayit.clicked.connect(lambda: self.signal_switch_window.emit(1))
        
        # Çıkış ve Randevularım Sinyalleri
        if self.btn_cikis: self.btn_cikis.clicked.connect(lambda: self.signal_cikis_yap.emit())
        if self.btn_randevu: self.btn_randevu.clicked.connect(lambda: self.signal_randevularim_git.emit())

        # Arama ve Slider
        if hasattr(self, 'arama_input'):
            self.arama_input.textChanged.connect(self.hizli_arama_yap)
        if hasattr(self, 'fiyat_slider') and hasattr(self, 'fiyat_aralik_label'):
            self.fiyat_slider.valueChanged.connect(
                lambda v: self.fiyat_aralik_label.setText(f"Maksimum Fiyat: {v:,} TL".replace(",", "."))
            )

    def hizli_arama_yap(self): #arama çubuğunda kullanılıyo
        metin = self.arama_input.text().strip().lower()
        if not metin:
            self.load_arac_kartlari(self.arac_verileri)
            return
        filtrelenmis = [a for a in self.arac_verileri if metin in f"{a.get('marka','')} {a.get('model','')} {a.get('yil','')}".lower()]
        self.load_arac_kartlari(filtrelenmis)

    def filtreleri_calistir(self): #Filtrelerin işlevleri burada
        secilen_marka = self.marka_combo.currentText() if hasattr(self, 'marka_combo') else "Marka Seçiniz"
        secilen_yil = self.yil_combo.currentText() if hasattr(self, 'yil_combo') else "Yıl Seçiniz"
        max_fiyat = self.fiyat_slider.value() if hasattr(self, 'fiyat_slider') else 22000000

        filtrelenmis_liste = []
        for arac in self.arac_verileri:
            uygun = True
            if secilen_marka != "Marka Seçiniz" and str(arac.get('marka', '')).lower() != secilen_marka.lower(): uygun = False
            if uygun and secilen_yil != "Yıl Seçiniz" and str(arac.get('yil', '')) != str(secilen_yil): uygun = False
            if uygun:
                try:
                    fiyat_ham = str(arac.get('fiyat', 0)).replace('.', '').replace(',', '').replace(' TL', '')
                    if float(fiyat_ham) > float(max_fiyat): uygun = False
                except: pass
            if uygun: filtrelenmis_liste.append(arac)
        
        self.load_arac_kartlari(filtrelenmis_liste)
        if not filtrelenmis_liste: show_message("Bilgi", "Uygun araç bulunamadı.")

    def filtreleri_sifirla(self):
        if hasattr(self, 'marka_combo'): self.marka_combo.setCurrentIndex(0)
        if hasattr(self, 'yil_combo'): self.yil_combo.setCurrentIndex(0)
        if hasattr(self, 'fiyat_slider'): 
            self.fiyat_slider.setValue(22000000)
            self.fiyat_aralik_label.setText("Maksimum Fiyat: 22.000.000 TL")
        if hasattr(self, 'arama_input'): self.arama_input.clear()
        self.load_arac_kartlari(self.arac_verileri)

    def kullanici_durumunu_guncelle(self, giris_yapildi_mi, kullanici_adi=""):
        """Giriş durumuna göre butonları takas eder"""
        if giris_yapildi_mi:
            # Giriş yapıldıysa: Giriş/Kayıt Gizle, Randevu/Çıkış Göster
            if self.btn_giris: self.btn_giris.hide()
            if self.btn_kayit: self.btn_kayit.hide()
            if self.btn_randevu: self.btn_randevu.show()
            if self.btn_cikis: self.btn_cikis.show()
            if self.lbl_kullanici: 
                self.lbl_kullanici.setText(f"Hoş geldiniz, {kullanici_adi}")
                self.lbl_kullanici.show()
        else:
            # Giriş yoksa: Giriş/Kayıt Göster, Randevu/Çıkış Gizle
            if self.btn_giris: self.btn_giris.show()
            if self.btn_kayit: self.btn_kayit.show()
            if self.btn_randevu: self.btn_randevu.hide()
            if self.btn_cikis: self.btn_cikis.hide()
            if self.lbl_kullanici: 
                self.lbl_kullanici.clear()
                self.lbl_kullanici.hide()

    def load_arac_kartlari(self, arac_list):
        self.current_list = arac_list
        self.rearrange_grid()

    def rearrange_grid(self):
        if not hasattr(self, 'arac_kartlari_layout'): return
        while self.arac_kartlari_layout.count():
            item = self.arac_kartlari_layout.takeAt(0)
            if item.widget(): item.widget().deleteLater()
        col_count = 6
        for index, arac in enumerate(self.current_list):
            card = AracKart(arac); card.signal_card_clicked.connect(self.signal_show_details)
            self.arac_kartlari_layout.addWidget(card, index // col_count, index % col_count)

# Giriş ekranı
class GirisEkrani(QWidget):
    signal_switch_window = pyqtSignal(int)
    signal_login_success = pyqtSignal(str, str) # verileri başarılı almış mı

    def __init__(self):
        super().__init__()
        try: uic.loadUi("giris_ekrani.ui", self)
        except: pass
        if hasattr(self, 'giris_yap_buton'): 
            self.giris_yap_buton.clicked.connect(self.giris_kontrol)
        if hasattr(self, 'kayit_ol'): 
            self.kayit_ol.mousePressEvent = lambda e: self.signal_switch_window.emit(1) #Giriş ekranından kayıt ekranına bağlantısı

    def giris_kontrol(self): #girilen veriler boş değilse veritabanından kontrol yapıyor
        email = self.email.text().strip() if hasattr(self, 'email') else ""
        sifre = self.sifre.text().strip() if hasattr(self, 'sifre') else ""
        db = get_mongo_db()
        if db is not None:
            user = db[COLLECTION_KULLANICILAR].find_one({"email": email, "sifre": hash_sifre(sifre)})
            if user:
                self.signal_login_success.emit(user.get("ad_soyad", "Kullanıcı"), email)
            else: 
                show_message("Hata", "E-posta veya şifre hatalı!", QMessageBox.Critical)
# Kayit ekranı
class KayitEkrani(QWidget):
    signal_switch_window = pyqtSignal(int)

    def __init__(self):
        super().__init__()

        try:
            uic.loadUi("kayıt_ekrani.ui", self)
        except Exception as e:
            print("Kayıt UI yüklenemedi:", e)
            return

        if hasattr(self, 'kayit_ol_buton'):
            self.kayit_ol_buton.clicked.connect(self.kayit_kontrol)

        if hasattr(self, 'giris_yap_link'):
            self.giris_yap_link.mousePressEvent = lambda e: self.signal_switch_window.emit(0)

    def email_gecerli_mi(self,email):
        pattern = r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$"
        return re.match(pattern, email) is not None

    def kayit_kontrol(self):
        ad = self.ad_soyad.text().strip()
        mail = self.email.text().strip()
        sifre1 = self.sifre.text().strip()
        sifre2 = self.sifre_tekrar.text().strip()

        # boş alan kontrolü
        if not ad or not mail or not sifre1 or not sifre2:
            QMessageBox.warning(self, "Hata", "Lütfen tüm alanları doldurun!")
            return

        # e-posta format kontrolü
        if not self.email_gecerli_mi(mail):
            QMessageBox.warning(
                self,
                "Hata",
                "Geçerli bir e-posta adresi giriniz.\nÖrnek: isim@gmail.com"
            )
            return

        # şifre uyuşma kontrolü
        if sifre1 != sifre2:
            QMessageBox.warning(self, "Hata", "Şifreler uyuşmuyor!")
            return

        db = get_mongo_db()
        if db is None:
            QMessageBox.critical(self, "Hata", "Veritabanı bağlantısı yok!")
            return

        # e-posta daha önce kayıtlı mı
        if db[COLLECTION_KULLANICILAR].find_one({"email": mail}):
            QMessageBox.warning(self, "Hata", "Bu e-posta zaten kayıtlı!")
            return

        # kayıt işlemi
        db[COLLECTION_KULLANICILAR].insert_one({
            "ad_soyad": ad,
            "email": mail,
            "sifre": hash_sifre(sifre1)
        })

        QMessageBox.information(self, "Başarılı", "Kayıt başarıyla tamamlandı!")
        self.signal_switch_window.emit(0)

#Araç detay ekranı
class AracDetayEkrani(QWidget):
    signal_switch_window = pyqtSignal(int)
    signal_randevu_olustur = pyqtSignal(dict)
    def __init__(self):
        super().__init__()
        try: uic.loadUi("arac_detay_ekrani.ui", self)
        except: pass
        if hasattr(self, 'geri_don_btn'): self.geri_don_btn.clicked.connect(lambda: self.signal_switch_window.emit(2))
        if hasattr(self, 'randevu_olustur_btn'): self.randevu_olustur_btn.clicked.connect(lambda: self.signal_randevu_olustur.emit(self.arac_data))

    def load_arac_data(self, data):
        self.arac_data = data
        if hasattr(self, 'detay_baslik_label'): self.detay_baslik_label.setText(f"{data.get('marka','')} {data.get('model','')} ({data.get('yil','')})")
        if hasattr(self, 'fiyat_label'): self.fiyat_label.setText(f"{data.get('fiyat', 0):,} TL")
        if hasattr(self, 'aciklama_detay_label'): self.aciklama_detay_label.setText(data.get('aciklama', ''))
        teknik = data.get('teknik_detaylar', [])
        if hasattr(self, 'teknik_ozellikler_label'): self.teknik_ozellikler_label.setText("\n".join([f"• {m}" for m in teknik]) if isinstance(teknik, list) else str(teknik))
        resim = data.get('resim')
        if resim and os.path.exists(resim) and hasattr(self, 'foto_yer_tutucu'):
            self.foto_yer_tutucu.setPixmap(QPixmap(resim).scaled(self.foto_yer_tutucu.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))

# Randevu ekranı
class RandevuOlusturmaEkrani(QWidget):
    signal_switch_window = pyqtSignal(int)

    def __init__(self):
        super().__init__()
        self.setAttribute(Qt.WA_StyledBackground, True)
        try:
            uic.loadUi("randevu_olusturma_ekrani.ui", self)
        except Exception as e:
            print("UI yüklenemedi:", e)
            return
        
        # Geçmiş tarihlerin seçilmesini engelle
        self.randevu_takvim.setMinimumDate(QDate.currentDate())
        self.randevu_takvim.selectionChanged.connect(self.saatleri_doldur)

        if hasattr(self, "geri_don_randevu_btn"):
            self.geri_don_randevu_btn.clicked.connect(lambda: self.signal_switch_window.emit(2))

        if hasattr(self, "randevu_kaydet_btn"):
            self.randevu_kaydet_btn.clicked.connect(self.randevu_onayla_kontrol)

        self.saatleri_doldur()
        self.arac_data = {}
        self.aktif_kullanici_email = "" 
        self.aktif_kullanici_ad = ""

    def saatleri_doldur(self):
        """Seçilen tarihe göre uygun saatleri listeler"""
        self.saat_combo.clear()
        self.saat_combo.addItem("Saat Seçiniz")
        secili_tarih = self.randevu_takvim.selectedDate()
        bugun = QDate.currentDate()
        simdi = QTime.currentTime()

        saatler = [QTime(9, 0), QTime(10, 0), QTime(11, 0), QTime(13, 0), 
                   QTime(14, 0), QTime(15, 0), QTime(16, 0), QTime(17, 0)]

        for saat in saatler:
            # Eğer seçilen gün bugünse, geçmiş saatleri listeye ekleme
            if secili_tarih == bugun and saat <= simdi:
                continue
            self.saat_combo.addItem(saat.toString("HH:mm"))

    def randevu_onayla_kontrol(self):
        """Giriş yapan kullanıcı ile formdaki verileri karşılaştırır ve kaydeder"""
        isim = self.musteri_isim_input.text().strip()
        email = self.musteri_email_input.text().strip()
        saat = self.saat_combo.currentText()
        tarih = self.randevu_takvim.selectedDate().toString("dd.MM.yyyy")

        if not isim or not email or saat == "Saat Seçiniz":
            show_message("Eksik Bilgi", "Lütfen tüm alanları doldurunuz.", QMessageBox.Warning)
            return

        # --- GÜVENLİK KONTROLÜ ---
        if email.lower() != self.aktif_kullanici_email.lower():
            show_message("Hatalı Bilgi", "Sadece kendi e-posta adresinizle randevu alabilirsiniz!", QMessageBox.Critical)
            return
        
        if isim.lower() != self.aktif_kullanici_ad.lower():
            show_message("Hatalı Bilgi", f"Sadece kendi adınız ({self.aktif_kullanici_ad}) ile randevu alabilirsiniz!", QMessageBox.Critical)
            return

        # Veritabanı Kayıt
        db = get_mongo_db()
        if db is not None:
            randevu = {
                "musteri_ad": isim,
                "email": email,
                "tarih": tarih,
                "saat": saat,
                "arac_marka": self.arac_data.get("marka", ""),
                "arac_model": self.arac_data.get("model", ""),
                "resim": self.arac_data.get("resim", ""),
                "durum": "Onaylandı"
            }
            try:
                db[COLLECTION_RANDEVULAR].insert_one(randevu)
                show_message("Başarılı", "Randevunuz başarıyla oluşturuldu.")
                self.signal_switch_window.emit(2) # Ana ekrana dön
            except Exception as e:
                show_message("Hata", f"Veritabanı hatası: {e}", QMessageBox.Critical)

    def load_arac_for_appointment(self, data, user_email, user_ad):
        """WindowController'dan gelen verileri ekrana yükler"""
        self.arac_data = data
        self.aktif_kullanici_email = user_email
        self.aktif_kullanici_ad = user_ad
        
        # Form alanlarını otomatik doldur (Kullanıcıya kolaylık)
        if hasattr(self, "musteri_email_input"):
            self.musteri_email_input.setText(user_email)
        
        if hasattr(self, "musteri_isim_input"):
            self.musteri_isim_input.setText(user_ad)

        if hasattr(self, "arac_ad_label"):
            self.arac_ad_label.setText(f"{data.get('marka','')} {data.get('model','')}")

        # Araç görselini yükle
        label_foto = getattr(self, "lbl_foto", getattr(self, "arac_foto_placeholder", None))
        
        if label_foto:
            resim_yolu = data.get('resim')
            if resim_yolu and os.path.exists(str(resim_yolu)):
                pixmap = QPixmap(str(resim_yolu))
                label_foto.setPixmap(pixmap.scaled(label_foto.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))
                label_foto.setText("") 
            else:
                label_foto.setText("Resim Yok")

class RandevuOgesi(QWidget):
    def __init__(self, veri, ana_ekran):
        super().__init__()
        self.veri = veri
        self.ana_ekran = ana_ekran 
        
        uic.loadUi("randevu_kart_ogesi.ui", self)
        
        # VERİTABANI ANAHTARLARINI DÜZELTTİK
        marka = veri.get("arac_marka", "")
        model = veri.get("arac_model", "")
        self.lbl_arac_ad.setText(f"{marka} {model}")
        self.lbl_tarih_saat.setText(f"📅 {veri.get('tarih')} | ⏰ {veri.get('saat')}")

        # Resim Yükleme Kısmı
        resim_yolu = veri.get("resim")
        if resim_yolu and os.path.exists(str(resim_yolu)) and hasattr(self, 'lbl_foto'):
            pixmap = QPixmap(str(resim_yolu))
            self.lbl_foto.setPixmap(pixmap.scaled(self.lbl_foto.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))
        
        # Butona tıklama olayı
        self.btn_iptal.clicked.connect(self.randevu_iptal_et)

    def randevu_iptal_et(self):
        onay = QMessageBox.question(self, "Onay", "Bu randevuyu iptal etmek istediğinize emin misiniz?", 
                                    QMessageBox.Yes | QMessageBox.No)
        
        if onay == QMessageBox.Yes:
            db = get_mongo_db()
            if db is not None:
                try:
                    randevu_id = self.veri.get("_id")
                    db[COLLECTION_RANDEVULAR].delete_one({"_id": ObjectId(randevu_id)})
                    
                    show_message("Başarılı", "Randevunuz iptal edildi.")
                    # Listeyi yenile
                    self.ana_ekran.randevulari_listele(self.veri.get("email"))
                except Exception as e:
                    show_message("Hata", f"Silme işlemi başarısız: {e}", QMessageBox.Critical)

# Randevuları listeleyen ana ekran sınıfı
class KullaniciRandevuEkrani(QWidget):
    signal_switch_window = pyqtSignal(int)

    def __init__(self):
        super().__init__()
        uic.loadUi("kullanici_randevulari.ui", self)
        self.setAttribute(Qt.WA_StyledBackground, True)
        
        if hasattr(self, 'btn_geri'):
            self.btn_geri.clicked.connect(lambda: self.signal_switch_window.emit(2))

    def randevulari_listele(self, email):
        # 1. Mevcut kartları temizle (Sadece en alttaki Spacer kalsın)
        while self.randevu_listesi_layout.count() > 1:
            item = self.randevu_listesi_layout.takeAt(0)
            if item and item.widget():
                item.widget().deleteLater()

        db = get_mongo_db()
        if db is not None:
            # 2. Verileri çek
            randevular = list(db[COLLECTION_RANDEVULAR].find({"email": email}))
            
            if not randevular:
                print("Bu kullanıcıya ait randevu bulunamadı.")
                return

            for r in randevular:
                try:
                    # 3. Kartı oluştur ve ekle
                    kart = RandevuOgesi(r, self) 
                    # Spacer'ın üstüne yerleştir
                    self.randevu_listesi_layout.insertWidget(self.randevu_listesi_layout.count() - 1, kart)
                except Exception as e:
                    print(f"Kart ekleme hatası: {e}")
# Adminin ekranı bu
class AdminPanelEkrani(QWidget):
    signal_switch_window = pyqtSignal(int)

    def __init__(self):
        super().__init__()

        self.setAttribute(Qt.WA_StyledBackground, True)

        try:
            uic.loadUi("admin_paneli.ui", self)
        except Exception as e:
            print("Admin UI Yüklenemedi:", e)
            return

        # Çıkış butonuyla programa dönüyor
        if hasattr(self, 'btn_cikis'):
            self.btn_cikis.clicked.connect(
                lambda: self.signal_switch_window.emit(2)
            )

        # Randevuları gör butonu hep açık 
        if hasattr(self, 'btn_randevular'):
            self.btn_randevular.clicked.connect(self.randevulari_yukle)

        # Tabloyu kısmı bu fonksiyonda oluşuyo
        self.tabloyu_hazirla()

        # Admin sayfası açılınca mongodan randevuları çekiyo ve yüklüyo
        self.randevulari_yukle()

    def tabloyu_hazirla(self):
        if not hasattr(self, 'tableWidget'):
            return

        self.tableWidget.setColumnCount(5) #5 sütunluk tablo
        self.tableWidget.setHorizontalHeaderLabels([
            "Müşteri Adı",
            "Araç Model",
            "Tarih",
            "Saat",
            "Durum"
        ])

        self.tableWidget.horizontalHeader().setStretchLastSection(True)
        self.tableWidget.setEditTriggers(self.tableWidget.NoEditTriggers)
        self.tableWidget.setSelectionBehavior(self.tableWidget.SelectRows)

    def randevulari_yukle(self):
        if not hasattr(self, 'tableWidget'):
            return

        db = get_mongo_db()
        if db is None:
            print("MongoDB bağlantısı yok")
            return

        randevular = list(db[COLLECTION_RANDEVULAR].find())

        self.tableWidget.setRowCount(len(randevular))

        for row, r in enumerate(randevular):
            self.tableWidget.setItem(
                row, 0, QTableWidgetItem(str(r.get("musteri_ad", "Bilinmiyor")))
            )
            self.tableWidget.setItem(
                row, 1, QTableWidgetItem(str(r.get("arac_model", "-")))
            )
            self.tableWidget.setItem(
                row, 2, QTableWidgetItem(str(r.get("tarih", "-")))
            )
            self.tableWidget.setItem(
                row, 3, QTableWidgetItem(str(r.get("saat", "-")))
            )
            self.tableWidget.setItem(
                row, 4, QTableWidgetItem(str(r.get("durum", "Bekliyor")))
            )

# Tüm classları bu kontrol ediyor
class WindowController(QMainWindow):
    def __init__(self):
        super().__init__()
        self.stacked_widget = QStackedWidget()
        self.setCentralWidget(self.stacked_widget)
        self.is_logged_in = False
        self.aktif_kullanici_email = ""
        self.aktif_kullanici_ad = ""

        db = get_mongo_db()
        self.veritabani_araclari = list(db[COLLECTION_ARACLAR].find()) if db is not None else []
        
        # EKRAN NESNELERİNİ OLUŞTUR
        self.giris = GirisEkrani()
        self.kayit = KayitEkrani() 
        self.arama = Ana_Ekran(self.veritabani_araclari)
        self.detay = AracDetayEkrani()
        self.randevu_al = RandevuOlusturmaEkrani()
        self.admin = AdminPanelEkrani() 
        self.randevularim = KullaniciRandevuEkrani() # Yeni eklenen ekran

        # STACKED WIDGET'A EKLE (Sıralama Önemli!)
        # 0:Giriş, 1:Kayıt, 2:Ana, 3:Detay, 4:RandevuAl, 5:Admin, 6:Randevularım
        for w in [self.giris, self.kayit, self.arama, self.detay, 
                  self.randevu_al, self.admin, self.randevularim]: 
            self.stacked_widget.addWidget(w)
        
        # SİNYAL BAĞLANTILARI
        self.giris.signal_switch_window.connect(self.switch)
        self.kayit.signal_switch_window.connect(self.switch)
        self.arama.signal_switch_window.connect(self.switch)
        self.detay.signal_switch_window.connect(self.switch)
        self.randevu_al.signal_switch_window.connect(self.switch)
        self.admin.signal_switch_window.connect(self.switch)
        self.randevularim.signal_switch_window.connect(self.switch)
        
        self.giris.signal_login_success.connect(self.user_logged_in)
        self.arama.signal_show_details.connect(self.check_login_and_show_details)
        self.arama.signal_cikis_yap.connect(self.user_logged_out)
        self.arama.signal_randevularim_git.connect(self.randevulari_goster)
        self.detay.signal_randevu_olustur.connect(self.randevu_hazirla_ve_gec)
        
        self.switch(2) # Uygulama Ana Ekran ile başlar
        self.resize(1200, 800)

    def check_login_and_show_details(self, data):
        """Kart tıklandığında giriş yapılmış mı bakar ve detay sayfasına yönlendirir"""
        if self.is_logged_in: 
            self.detay.load_arac_data(data)
            self.switch(3) # Detay ekranı indexi
        else:
            # Giriş yapılmamışsa sorar
            cevap = QMessageBox.question(self, "Giriş Gerekli", 
                                        "Araç detaylarını görmek için giriş yapmalısınız. Giriş ekranına gidilsin mi?", 
                                        QMessageBox.Yes | QMessageBox.No)
            if cevap == QMessageBox.Yes: 
                self.switch(0) # Giriş ekranı indexi

    def switch(self, i): 
        self.stacked_widget.setCurrentIndex(i)

    def randevulari_goster(self):
        if self.is_logged_in:
            # 1. Önce verileri yükle
            self.randevularim.randevulari_listele(self.aktif_kullanici_email)
            # 2. Sonra ekranı değiştir (Index 6)
            self.switch(6)
        else:
            show_message("Giriş Gerekli", "Randevularınızı görmek için lütfen giriş yapın.")
            self.switch(0)

    def randevu_hazirla_ve_gec(self, arac_data):
        """Detay ekranından 'Randevu Al' butonuna basınca çalışır"""
        if self.is_logged_in:
            self.randevu_al.load_arac_for_appointment(arac_data, self.aktif_kullanici_email, self.aktif_kullanici_ad)
            self.switch(4)
        else:
            self.switch(0)

    def user_logged_in(self, ad, email):
        self.is_logged_in = True
        self.aktif_kullanici_email = email
        self.aktif_kullanici_ad = ad
        if email == "esma.bolek@ogr.dpu.edu.tr":
            self.switch(5) # Admin paneline git
        else:
            self.arama.kullanici_durumunu_guncelle(True, ad)
            self.switch(2) # Ana ekrana dön

    def user_logged_out(self):
        self.is_logged_in = False
        self.aktif_kullanici_email = ""
        self.arama.kullanici_durumunu_guncelle(False)
        self.switch(2)

if __name__ == "__main__":
    app = QApplication(sys.argv); win = WindowController(); win.show(); sys.exit(app.exec_())