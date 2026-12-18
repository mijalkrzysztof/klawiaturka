# Klawiaturka Zigbee

[**Otwórz konfigurator**](https://mijalkrzysztof.github.io/klawiaturka/) · [Konfigurator 3.0](https://mijalkrzysztof.github.io/klawiaturka/klawiaturka-v3.0/)

Zbuduj klawiaturę do Home Assistanta na ESP32-C6 lub ESP32-H2. W przeglądarce wybierasz płytkę, rozmiar matrycy i piny. Konfigurator generuje szkic Arduino. Po sparowaniu urządzenia w Zigbee2MQTT przypisujesz akcje w Home Assistant.

**Przykład** — matryca 3 × 4 daje 12 klawiszy i 36 akcji. Jeden klawisz może przełączać lampę pojedynczym kliknięciem, uruchamiać scenę dwuklikiem i wyłączać światła po przytrzymaniu.

## Pierwsze uruchomienie

1. Otwórz konfigurator i sprawdź wersję w nagłówku. Wybór płytki jest dostępny od wersji 3.1.
2. Wybierz płytkę, a następnie ustaw liczbę wierszy i kolumn. Każdy wymiar może mieć od 1 do 6 linii. Limit to 24 klawisze i 72 akcje, o ile wystarczy GPIO.
3. Kliknij **Dobierz piny** albo wpisz numery GPIO zgodne z przewodami. Otwórz **Schemat połączeń**. Każdy przycisk łączy jeden wiersz z jedną kolumną. K1 znajduje się w lewym górnym rogu.
4. Na pierwszy test wyłącz RGB. Jeśli nie masz dzielnika do pomiaru baterii, wyłącz też pomiar w sekcji **Bateria i uśpienie**.
5. Zapisz profil JSON i kliknij **Pobierz szkic Arduino (.ino)**. Zachowaj kopię działającego programu przed wgraniem nowego.
6. Zainstaluj konwerter Zigbee2MQTT przed pierwszym parowaniem. Po wgraniu szkicu włącz dołączanie urządzeń w Zigbee2MQTT i uruchom klawiaturę.

## Płytki w konfiguratorze 3.1

| Płytka | Flash | Arduino IDE | ADC baterii | RGB DATA / EN |
|---|---:|---|---:|---|
| DFRobot Beetle ESP32-C6 | 4 MB | ESP32C6 Dev Module | 0 | 6 / 7 |
| ESP32-C6-DevKitM-1 N4 | 4 MB | ESP32C6 Dev Module | 0 | 6 / 7 |
| ESP32-C6-DevKitC-1 N8 | 8 MB | ESP32C6 Dev Module | 0 | 6 / 7 |
| Seeed Studio XIAO ESP32C6 | 4 MB | XIAO_ESP32C6 | 0 | 1 / 2 |
| ESP32-H2-DevKitM-1 N4 lub N4S | 4 MB | ESP32H2 Dev Module | 1 | 4 / 5 |

Numery w tabeli oznaczają GPIO. Sprawdź wariant sprzętu w dokumentacji producenta dostępnej w konfiguratorze. Zmiana płytki przywraca sugerowane piny i wyłącza RGB oraz odwrócenie kolumn. Profile JSON z wersji 3.0 otwierają się jako Beetle z włączonym pomiarem baterii.

Dla **Beetle 3 × 4** domyślne wiersze od góry to GPIO 21, 22, 23. Kolumny od lewej to GPIO 20, 19, 16, 17. Jeśli kolejność jest lustrzana, zaznacz **Odwróć kolejność kolumn** i wygeneruj szkic ponownie.

## Wgrywanie programu

### Arduino IDE

Zapisz szkic w folderze `klawiatura_universal/klawiatura_universal.ino`. Profil przygotowano dla pakietu ESP32 4.0.0. W menu **Tools** wybierz płytkę z tabeli i ustaw poniższe opcje.

| Opcja | Wartość |
|---|---|
| Zigbee Mode | Zigbee ED |
| Flash Size | Zgodnie z tabelą |
| Partition Scheme | Zigbee 4MB with spiffs, również dla N8 |
| USB CDC On Boot | Enabled |
| Erase All Flash Before Sketch Upload | Disabled |
| Port | Port USB płytki, na Macu np. `/dev/cu.usbmodem…` |

Kliknij **Verify**, następnie **Upload**. Monitor portu szeregowego ustaw na 115200. Zmiana układu partycji może naruszyć zapisane dane.

### Opcjonalnie przez USB na macOS

W sekcji **Wgrywanie przez USB** pobierz pakiet zgodny z wersją konfiguratora. Rozpakuj go i przeczytaj `USB.txt`. W Terminalu wpisz `python3`, dodaj spację, przeciągnij `usb.py` do okna Terminala i naciśnij Enter. Pozostaw Terminal otwarty.

Lokalny panel korzysta z Pythona 3 i Arduino CLI. Wczytaj profil JSON, zamknij monitor portu w Arduino IDE, wybierz port i kliknij **Kompiluj**. Po sprawdzeniu płytki wybierz **Wgraj przez USB**. Zakończ program skrótem Ctrl+C w Terminalu.

## Zigbee2MQTT i Home Assistant

W konfiguratorze rozwiń **Jak wgrać szkic i dodać klawiaturę?** i pobierz pakiet integracji. Przed zmianami zrób kopię konfiguracji. Jeśli używasz już działającej integracji KB2, kolejne klawiatury możesz dodawać bez ponownego kopiowania plików.

1. Skopiuj `zigbee2mqtt/klawiatura_universal.mjs` do katalogu `external_converters` w katalogu danych Zigbee2MQTT. Sprawdź, czy Zigbee2MQTT zezwala na zewnętrzne konwertery JS. Zrestartuj Zigbee2MQTT i sprawdź log ładowania.
2. Skopiuj cały folder `homeassistant/custom_components/klawiatura_manager` do `/config/custom_components/klawiatura_manager`.
3. Skopiuj `homeassistant/packages/klawiatura_manager.yaml` do `/config/packages/` oraz `homeassistant/www/klawiatura-manager.js` do `/config/www/`.
4. Jeśli pakiety nie są jeszcze włączone, dodaj poniższy wpis do konfiguracji **Home Assistanta**. Gdy sekcja `homeassistant:` już istnieje, dopisz do niej tylko wiersz `packages`. Zachowaj istniejący sposób wczytywania pakietów, jeśli jest już skonfigurowany.

```yaml
homeassistant:
  packages: !include_dir_named packages
```

5. Sprawdź konfigurację i zrestartuj Home Assistant. Dodaj zasób panelu `/local/klawiatura-manager.js?v=201` jako **JavaScript Module**. Dodaj kartę ręczną z następującą zawartością.

```yaml
type: custom:klawiatura-manager
```

6. Wybierz klawiaturę, klawisz i gest. Wpisz fragment nazwy encji lub jej identyfikatora, wybierz działanie i zapisz. Przetestuj najpierw pojedynczą lampę. Jeśli używasz starszych automatyzacji, unikaj podwójnego przypisania tej samej akcji.

## Zasilanie i RGB

- Pomiar pojedynczego ogniwa 18650 wymaga dzielnika napięcia 1:2. **Nie podłączaj ogniwa bezpośrednio do GPIO.** Wskazanie procentowe jest orientacyjne.
- Przy włączonym pomiarze domyślne raporty trafiają do systemu po połączeniu, po rozpoznaniu gestu i co 720 minut. Czas pracy sprawdź pomiarem prądu na gotowym urządzeniu.
- RGB wymaga biblioteki Adafruit NeoPixel i odpowiednio dobranego zasilania. Pin EN steruje zewnętrznym układem zasilającym. Sprawdź jego polaryzację. Wygaszanie ustawione na 0 może utrzymywać diody włączone i opóźniać uśpienie.

## Rozwiązywanie problemów

| Objaw | Co sprawdzić |
|---|---|
| Na stronie widać starą wersję | Sprawdź, czy nowy `index.html` jest w katalogu głównym gałęzi publikowanej przez Pages. Plik w podfolderze ma osobny adres. |
| Błąd Zigbee ED | Wybierz właściwą płytkę, tryb Zigbee ED i partycję Zigbee. |
| Wgrywanie zatrzymuje się na Connecting | Sprawdź przewód do transmisji danych i port USB. Unikaj `Bluetooth-Incoming-Port`. |
| Karta nie istnieje | Sprawdź ścieżkę zasobu JS i odśwież przeglądarkę. |
| Lista klawiatur jest pusta | Sprawdź model KB2 w Zigbee2MQTT, konwerter, temat MQTT i stan `sensor.klawiatura_manager`. |
| Konieczne ponowne parowanie | Przytrzymanie BOOT przez 5 sekund podczas pracy usuwa ustawienia parowania. Użyj tej funkcji tylko wtedy, gdy chcesz zresetować urządzenie. |

## Stan projektu

Wersja 3.1 jest testowa. Sprawdzono generowanie szkiców, logikę profili i symulacje USB, konwertera oraz integracji. Nowe profile wymagają potwierdzenia na fizycznych płytkach. Przed publikacją własnych plików usuń hasła, tokeny i klucze sieci Zigbee.
