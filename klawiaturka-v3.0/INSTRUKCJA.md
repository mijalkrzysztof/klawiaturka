# Klawiatura Zigbee 2.0 UNIVERSAL — wydanie testowe

## Co jest w archiwum
- firmware/klawiatura_universal/klawiatura_universal.ino — szkic Arduino ESP32-C6.
- zigbee2mqtt/klawiatura_universal.mjs — 64 definicje wariantów modelu (32 rozmiary × RGB/bez RGB).
- homeassistant/custom_components/klawiatura_manager/ — lokalna integracja HA (wymagana do zapisu przypisań i automatycznych encji).
- homeassistant/packages/klawiatura_manager.yaml — ustawienia integracji.
- homeassistant/www/klawiatura-manager.js — karta z wyszukiwaniem encji, zarządzaniem klawiszami i RGB.
- tests/ — testy logiki z symulowanym MQTT; nie są potrzebne w HA.

## 0. Kopia zapasowa
Zachowaj działający szkic v1.2/v1.3, konwerter klawiaturka12.mjs (V5), pliki 36 encji i dotychczasowe przypisania. Wykonaj kopię zapasową HA i Zigbee2MQTT. Nie kasuj Flash istniejącej klawiatury.
Nowe urządzenia noszą model KB2-3x4-N (bez RGB) lub KB2-3x4-R (z RGB). Dotychczasowy model BeetleKeyboard12 nie jest zastępowany przez nowy konwerter. Najbezpieczniej zacząć od drugiej płytki. Jeśli testujesz dotychczasową, zmieniony model/klaster może wymagać ponownego interview lub parowania; powrót do starego firmware również może wymagać odświeżenia definicji. Nie usuwaj istniejącej konfiguracji w ciemno.

## 1. Dodaj nowy konwerter
Skopiuj klawiatura_universal.mjs do katalogu danych Zigbee2MQTT /external_converters (u Ciebie /config/zigbee2mqtt/external_converters). Pozostaw V5 dla starej klawiatury.
W configuration.yaml Zigbee2MQTT masz już advanced.enable_external_js: true. Zrestartuj tylko Z2M. Sprawdź logi ładowania. Alternatywnie użyj MQTT zigbee2mqtt/bridge/request/converter/save z JSON {"name":"klawiatura_universal.mjs","code":"pełna zawartość pliku JS jako string JSON"}; sprawdź odpowiedź bridge/response/converter/save. Nie publikuj pliku bez opakowania JSON.
W razie braku raportów sprawdź powiązanie endpointu 1, genAnalogInput → koordynator (configure robi je automatycznie, lecz wybudzone urządzenie musi odpowiedzieć). Nie włączaj raportów cyklicznych presentValue w Z2M: firmware raportuje ręcznie, a automatyczny raport ostatniej akcji mógłby ją powtórzyć.

## 2. Firmware — pierwsze uruchomienie bez RGB
W Arduino IDE otwórz folder/sketch klawiatura_universal.ino. Domyślna matryca 3×4, w poprawionej kolejności:
- rows: 21,22,23; cols: 20,19,16,17; BATTERY_PIN=0; BOOT=9.
- HAS_RGB=0 (bez LED, nie potrzeba Adafruit NeoPixel).
- ESP32C6 Dev Module, Zigbee ED, Zigbee 4MB with spiffs, USB CDC On Boot Enabled, Erase All Flash Before Sketch Upload Disabled dla zachowania parowania.
- Serial Monitor 115200.
- ENABLE_LOW_POWER=true to testowany projekt zarządzania energią, nie gwarancja poboru. Jeśli problemy z kompilacją/wybudzaniem, najpierw użyj odpowiedniej wersji Core, a do testu działania ustaw ENABLE_LOW_POWER=false. Jeśli sama biblioteka nie zawiera użytych API, potrzebna będzie poprawka kompilacji.
- BOOT 5 sekund resetuje parowanie (tylko na wyraźne życzenie).
- Raport po każdej rozpoznanej akcji, niezależny raport co 12 godzin, pierwszy po połączeniu. Nie zmieniaj zwykłych kodów 11…123; dla większej liczby klawiszy kod to klawisz*10+typ. Napięcie 2500…4500 mV; 6000 sygnalizuje uruchomienie/połączenie. Szacunkowy procent jest liniowy i wymaga kalibracji.
- Usypianie automatyczne przez PM, bez wymuszania esp_light_sleep_start; wymaga poprawnego wsparcia SDK. Testuj szybkie naciśnięcia po bezczynności oraz rzeczywisty pobór prądu, nie przypisuj istotnych funkcji przed testem.

Zmiana liczby przycisków: ustaw ROWS, COLS oraz tablice rowPins/colPins. Zakres kodu: po 1–6 rzędów/kolumn i maks. 24 klawisze, ale rzeczywisty limit to wolne i wyprowadzone GPIO płytki. Nie powtarzaj pinów i nie używaj GPIO0,9 oraz GPIO6/7 dla matrycy z RGB. Większy układ może wymagać ekspandera (nieobsługiwanego w tej wersji). Skoryguj kolejność przewodów LED względem numeracji klawiszy — kod zakłada kolejność liniową.

## 3. Menedżer HA
W Studio Code Server skopiuj:
1. Cały katalog homeassistant/custom_components/klawiatura_manager do /config/custom_components/klawiatura_manager (manifest.json i __init__.py muszą być razem).
2. homeassistant/packages/klawiatura_manager.yaml do /config/packages/ (masz już packages: !include_dir_named packages).
3. homeassistant/www/klawiatura-manager.js do /config/www/.

Ważne: plik YAML sam nie wystarczy — jest to własna integracja HA. Nie zmieniaj głównego mqtt: ani pliku konfiguracyjnego Z2M. W HA sprawdź konfigurację i zrestartuj. Ustawienia → Panele → Zasoby → dodaj moduł JavaScript /local/klawiatura-manager.js?v=200. Jeśli nie widzisz zasobów, włącz tryb zaawansowany. Sprawdź adres /local/klawiatura-manager.js w przeglądarce w tej samej instancji HA, jeśli karta się nie ładuje.
Dodaj ręczną kartę:
```yaml
type: custom:klawiatura-manager
```
Stan sensor.klawiatura_manager pokazuje liczbę rozpoznanych urządzeń. Domyślnie menedżer wykrywa tylko KB2; przy parowaniu nowej klawiatury oczekuje wiadomości bridge/devices z Z2M. Nowe eventy pojawiają się w HA przez MQTT Discovery. Ich ID zawiera adres IEEE (np. event.kb2_0011223344556677_1_single). Jeśli masz inny discovery_prefix, popraw YAML menedżera.
Ustawienia karty wymagają administratora HA; są zapisywane lokalnie przez Store integracji, nie przez przeglądarkę. Nie edytuj plików .storage ręcznie. Ponowny restart zachowuje przypisania. Przy zmianie nazwy urządzenia IEEE pozostaje kluczem mapowania. W razie zmniejszenia liczby klawiszy lub usunięcia urządzenia poprzednie discovery/encje mogą pozostać — usuń je ręcznie z HA/MQTT po weryfikacji. Nie przypisuj tej samej funkcji równocześnie w starych automatyzacjach i w menedżerze.
Aby przetestować także starą klawiaturę bez zmiany firmware, ustaw include_legacy: true w pakiecie menedżera i zrestartuj HA. Stare 36 encji pozostaną, pojawią się też nowe eventy (opcjonalne). Stary model nie dostaje sterowania RGB. Najpierw wykonaj test z niegroźnym światłem. Stary konwerter nie ma identyfikatora zdarzeń, więc nie oferuje tej samej ochrony przed duplikatami jak KB2.

## 4. Przypisania i RGB
W karcie wybierz urządzenie, klawisz, rodzaj akcji, wpisz fragment nazwy lub entity_id. Wyszukiwanie ignoruje wielkość liter i znaki diakrytyczne, ogranicza podgląd do pierwszych 60 wyników. Możesz filtrować domeną i wpisać pełny identyfikator ręcznie. Lista działa na istniejących encjach HA; nie ma jeszcze filtrowania po obszarze ani historii ostatnich wyborów. Złożone akcje przez skrypty HA.
RGB włącz dopiero po sprawdzeniu obwodu zasilania SK6812 MINI-E, prądu, poziomów logicznych i polaryzacji LED_EN. Dla RGB w szkicu ustaw HAS_RGB=1 i popraw LED_POWER_ACTIVE_HIGH do rzeczywistego obwodu. Zainstaluj Adafruit NeoPixel. GPIO6 DATA, GPIO7 EN. Domyślnie światło zgaszone, jasność maks. 25% (limit programowy nie zastępuje odpowiedniego zasilania). Tryby: stały, reaktywny, stan encji, pulsowanie, tęcza i fala. Menu pozwala ustawić indywidualne kolory aktywny/nieaktywny/nieznany, np. encja rolety i stan open. Konfiguracja timeout 0 pozostawia LED włączone i nie pozwala zasnąć; zwiększa pobór. Nie ma jeszcze automatycznego wykrycia zasilania USB, oddzielnych profili zasilania ani encji light.*; panel steruje poleceniami RGB przez własną usługę. RGB firmware nie zostało przetestowane sprzętowo.
Uśpione urządzenie może nie odebrać polecenia od razu. Naciśnij przycisk, aby umożliwić synchronizację; w razie potrzeby kliknij „Ponów synchronizację RGB”. Z2M potwierdza zapis atrybutu, nie rzeczywisty kolor LED. Zmiany stanów HA są przekazywane w oknie wybudzenia, w uśpieniu następna synchronizacja nastąpi po aktywności. Nie zakładaj natychmiastowej aktualizacji stanu LED przed fizycznym testem.

## 5. Testy przed użytkowaniem
- Kompilacja Arduino (Core 4.0.0 użytkownika i sprzęt nie są dostępne w środowisku testowym).
- Z2M: 12 klawiszy, wszystkie trzy akcje, powtórzenie tego samego przycisku, automatyczny binding.
- HA: 36 eventów, wyszukiwanie, zapis i odtworzenie przypisania po restarcie.
- Przyciśnięcie po 30 sekundach bezczynności i bez USB. Testuj każdy klawisz. Sprawdź prąd w stanie czuwania; 3000 mAh z rezerwą 15% na 90 dni wymaga średnio <=1,18 mA.
- Bateria: po akcji i niezależnie po 12 h; raport nie może uruchamiać automatyzacji.
- RGB: test jednej diody i małej jasności; następnie kolory, timeout, aktualizacja stanu i pobór.
- Po testach pierwszej klawiatury dodaj drugą o innej matrycy.

## Wykonane testy lokalne
node --check obu JS, python -m py_compile integracji, YAML parse, test_converter.mjs (64 warianty i wszystkie kody w symulacji), test_manager.py (36 discovery, duplikaty, retained, raport baterii i pakowanie RGB). Nie wykonano kompilacji dla ESP32, testów rzeczywistego Z2M/HA ani pomiarów sprzętowych. Wydanie testowe — nie zastępuje działającego v1.x przed walidacją.

Dokumentacja:
- https://docs.espressif.com/projects/arduino-esp32/en/latest/libraries/zigbee/ep_analog.html
- https://docs.espressif.com/projects/esp-idf/en/stable/esp32c6/api-reference/system/sleep_modes.html
- https://www.zigbee2mqtt.io/advanced/more/external_converters.html
- https://www.home-assistant.io/integrations/event.mqtt/
