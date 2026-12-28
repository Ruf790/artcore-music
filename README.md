# ArtCore Music

Аудиоплеер для Windows на движке **mpv** (libmpv) с интерфейсом на Qt. Третья программа семейства ArtCore — рядом с ArtCore Client и [ArtCore Player](https://github.com/Ruf790/artcore-player).

*An audio player for Windows on the mpv engine with a Qt interface. English below.*

## Возможности

- **Форматы:** MP3, FLAC (до 24/192), ALAC, AAC, Opus, Ogg Vorbis, WAV, APE, WavPack, DSD (DSF/DFF), WMA, TAK, TTA, Musepack; многоканальные FLAC/WAV/DSD, AC-3, E-AC-3, DTS, DTS-HD MA, TrueHD.
- **CUE-образы альбомов**: разбивка на треки (кодировки UTF-8 и cp1251, встроенный CUESHEET во FLAC/APE/WavPack); переход между треками образа без перезагрузки и без паузы.
- **5.1**: многоканальный PCM через WASAPI на устройство по умолчанию (или выбранное). Каналы: «как в Windows», «всегда 5.1» (7.1 сводится в 5.1) или стерео. Уровни **центра** и **сабвуфера**, расширение стерео до 5.1 (по желанию), **тест колонок** (розовый шум в каждой колонке по очереди).
- **Индикатор формата**: `FLAC 24/96 5.1 → PCM 6 кан.` — что в файле и что уходит в Windows.
- **Звук:** 10-полосный эквалайзер с пресетами, ReplayGain (по треку / альбому, предусиление, защита от перегрузки), **gapless**, **плавный переход** (crossfade, 1–12 с; внутри одного альбома можно оставить gapless).
- **Обложки и теги:** из тегов (ID3, Vorbis, MP4, APEv2) или `cover.jpg` / `folder.jpg` / `front.jpg` рядом с файлом; исполнитель, альбом, год, номер трека.
- **Плейлист:** папки (рекурсивно), перетаскивание, перестановка мышью, поиск, сортировка, повтор (трек / всё), перемешивание, `.m3u` / `.m3u8` (открыть и сохранить). Плейлист, трек и место в треке возвращаются при следующем запуске.
- **Информация о файле** (`F4`, меню трека или ⓘ под обложкой): название, исполнитель, альбом, жанр, композитор, год, трек, диск и комментарий правятся прямо в окне; формат, качество, размер, дата, ReplayGain, кодировщик и рейтинг; обложка — вложить в файл, заменить, убрать, сохранить; текст песни; CUE; все теги файла. ◀ ▶ (`Alt+←/→`) — по трекам плейлиста. Играющий трек после сохранения продолжает с того же места.
- **Вторая строка у трека**: `FLAC · 44.1 кГц · 1049 кбит/с · 30.8 МБ` (выключается в Настройки → Плейлист); у плейлиста и выделенных треков — общее время и размер. `Ctrl+C` — копировать файлы, `Alt+O` — показать в папке, «Отправить в другой плейлист».
- **Плейлисты во вкладках**, очередь «Играть следующим», ★ избранное и «Недавно играли», волна трека вместо полосы перемотки (у интернет-радио — живая волна того, что звучит сейчас), **тексты песен** (`.lrc` с подсветкой строки, `.txt` или из тегов), **редактор тегов** (в том числе для многих файлов и из имени файла), **интернет-радио** (`.pls`, `.m3u`, ссылки; «сейчас в эфире»).
- **A-B повтор** (кнопка «A-B» слева от управления или клавиша `B`): первое нажатие — точка A, второе — B, и кусок крутится по кругу, на волне он подсвечен; третье нажатие выключает.
- **Запись эфира** (кнопка «Запись» у радио или `Ctrl+R`): поток сохраняется как есть, без перекодирования (MP3 / AAC / Ogg), в `Музыка\ArtCore Radio\<станция>` — одним файлом или по трекам, по названиям из эфира. Повторное нажатие останавливает запись.
- **Скорость** 0.5–2× без изменения высоты тона (кнопка «1×» внизу), **закладки** в треке (`Ctrl+K`, флажки на волне, переход к закладке любого трека), **эффекты** (`Ctrl+E`): усиление басов, расширение стерео, реверберация «комната» / «зал», эхо, **баланс** и **моно** — в 5.1 они касаются только фронта, центр, сабвуфер и тыл не меняются.
- **Рейтинг** ★1–5 (колонка в плейлисте, `Ctrl+1…5`, `Ctrl+0` — снять), **статистика** (`Ctrl+I`): время прослушивания за сегодня / 7 / 30 дней / всё время, топ исполнителей и треков; **умные плейлисты**: «Чаще всего», «Рейтинг 4+», «Давно не слушал».
- **Спектр** под обложкой вместо уровней каналов (Настройки или правая кнопка по панели) и в отдельном окне на весь экран (`Shift+V`).
- **Обновление плейлистов из папок**: плейлист, собранный из папок, обновляется один раз при запуске и по `F5` — новые файлы добавляются, удалённые убираются (отключённый диск ничего не удаляет). Постоянного опроса диска нет. Очищенный плейлист о своих папках забывает, а убранные вручную треки сами не возвращаются. В меню плейлиста — «Убрать дубликаты» и «Убрать отсутствующие».
- **Удобство:** карточка Windows с обложкой и ⏮ ⏯ ⏭ (над громкостью и на экране блокировки), мини-плеер поверх окон (карточка или полоска, полупрозрачный, с волной), уровни по каналам 5.1 (под обложкой и вид комнаты — V), медиаклавиши клавиатуры (и в фоне), кнопки ⏮ ⏯ ⏭ в превью на панели задач, трей, таймер сна, горячие клавиши (F1 — список), RU / EN, **скины**: тёмный ArtCore и восемь светлых — Светлый, Бумага, Мята, Сакура, Небо, Лаванда, Персик, Снег (меню ☰ → Скин или Настройки; применяется сразу).
- **Цвета от обложки:** волна, кнопка ▶, играющая строка, уровни и мягкий отсвет за обложкой берут цвета альбома (выключается в Настройках).
- **Группы в плейлисте:** у альбома шапка с обложкой, исполнителем, годом, форматом, числом треков и временем; радиостанции и отдельные треки — своими группами; щелчок по шапке сворачивает группу. При поиске — обычный список.
- **Пульт для Android** ([ArtCore Music Remote](https://github.com/Ruf790/artcore-music-remote)): все плейлисты и альбомы на телефоне, запуск любого трека, ⏯ ⏹ ⏮ ⏭, перемотка, громкость, повтор, случайный порядок, обложки. Включается в Настройки → Пульт; телефон находит ПК в сети Wi-Fi сам, первое подключение — по 4-значному коду. Только локальная сеть.
- **«Открыть в ArtCore Sound»** (меню трека): файл трека — или выделенных треков, у CUE-альбома его общий файл — открывается в звуковом редакторе [ArtCore Sound](https://github.com/Ruf790/artcore-sound). Программа находит его сама; если его нет — предлагает скачать или указать `ArtCoreSound.exe`.
- **Установщик:** «Открыть с помощью» для аудиофайлов, `.cue`, `.m3u`, `.pls` — у каждого формата своя иконка; регистрация в Settings → Apps → Default apps; пункты «Воспроизвести / Добавить в ArtCore Music» в меню папок. Автообновление с GitHub Releases. Есть portable-версия.

## Настройка 5.1 (Sound Blaster Z + DTS Connect)

1. Settings → System → Sound → **Speakers (Sound Blaster Z)** → сделать устройством по умолчанию.
2. Control Panel → Sound → Speakers → **Configure** → **5.1 Surround**.
3. В Sound Blaster Control Panel включить **DTS Connect** (карта кодирует 6 каналов PCM в DTS и отдаёт по оптике).
4. В ArtCore Music: **Звук → Каналы** — «Как в Windows» или «Всегда 5.1», затем **Тест колонок** (Ctrl+T).

Плеер выводит PCM (без bitstream/passthrough): SPDIF занят картой, а DTS Connect сам кодирует поток.

## Сборка

`build.bat` (нужны Python 3.12/3.13 x64, 7-Zip, Inno Setup 6.3+): скачивает `libmpv-2.dll`, собирает `.exe` (PyInstaller) и установщик.
Запуск из исходников: `pip install -r requirements.txt`, `python tools/fetch_libmpv.py`, `python run.py`.
Тесты (Linux: libmpv, ffmpeg, Xvfb): `xvfb-run -a python -m pytest tests`.
Проверка пульта без телефона: `python tools/remote_client.py --find` (найти ПК в сети), `python tools/remote_client.py 192.168.1.10 --code 1234` (подключиться, показать плейлисты, play / pause / resume / stop).

---

## English

- **Formats:** MP3, FLAC (up to 24/192), ALAC, AAC, Opus, Vorbis, WAV, APE, WavPack, DSD (DSF/DFF) and more; multichannel FLAC/WAV/DSD, AC-3, DTS, DTS-HD MA, TrueHD.
- **CUE album images** split into tracks (UTF-8 / cp1251, embedded CUESHEET), seamless inside the image.
- **5.1** as multichannel PCM over WASAPI; channel mode (as in Windows / always 5.1 with 7.1 mixed down / stereo), centre and subwoofer levels, optional stereo → 5.1 upmix, a speaker test, and a format line like `FLAC 24/96 5.1 → PCM 6 ch`.
- Speed 0.5–2× (pitch kept), bookmarks (`Ctrl+K`), effects (`Ctrl+E`: bass boost, stereo widening, reverb, echo, balance and mono — in 5.1 the front only), ratings ★1–5 (`Ctrl+1…5`), statistics (`Ctrl+I`) and smart playlists (most played, rated 4+, not played lately), a spectrum analyser (under the cover or `Shift+V`), playlists updated from their folders at the start and on `F5` (no polling; a cleared list forgets its folders, tracks you removed stay out), removing duplicates.
- A-B repeat (`B`); recording the radio as it is sent, to one file or a file per track (`Ctrl+R`).
- Equalizer, ReplayGain, gapless playback, crossfade; cover art and tags; playlists with folders, drag & drop, repeat, shuffle, M3U/M3U8, resume on the next start.
- Live waveform for internet radio (what plays now, moving right to left); mini player (card or strip, translucent, with the waveform), 5.1 channel level meters (under the cover and a room view — V), global media keys, ⏮ ⏯ ⏭ in the taskbar preview, shortcuts (F1), Russian / English, **skins**: the ArtCore dark style and eight light ones — Light, Paper, Mint, Sakura, Sky, Lavender, Peach, Snow (menu ☰ → Skin, or Settings; applied at once).
- **File information** (`F4`): tags edited in place, format, quality, size, ReplayGain, encoder, rating; the cover (embed, replace, remove, save), lyrics, the CUE sheet and every tag as stored. ◀ ▶ go through the playlist. A playing track goes on from the same place after saving.
- **A format line under every title** (`FLAC · 44.1 kHz · 1049 kbps · 30.8 MB`, optional); `Ctrl+C` copies the files, `Alt+O` shows them in the folder, «Send to another playlist».
- **Colours from the cover:** the waveform, the ▶ button, the playing row, the meters and a soft glow behind the cover take the album's colours (can be turned off in Settings).
- **Playlist groups:** an album gets a header with its cover, artist, year, format, track count and length; radio stations and loose tracks get groups of their own; a click on a header folds the group. Searching shows a plain list.
- **«Open in ArtCore Sound»** (the track menu): the track's file — or those of the selected tracks, a CUE album's file once — opens in the [ArtCore Sound](https://github.com/Ruf790/artcore-sound) audio editor; not installed: download it or locate `ArtCoreSound.exe`.
- **Android remote** ([ArtCore Music Remote](https://github.com/Ruf790/artcore-music-remote)): every playlist and album on the phone, start any track, ⏯ ⏹ ⏮ ⏭, seek, volume, repeat, shuffle, covers. Turn it on in Settings → Remote; the phone finds the PC on the Wi-Fi by itself and pairs once with a 4-digit code. Local network only.
- Installer with "Open with", Default apps registration and a folder menu; self-update from GitHub Releases; a portable zip.

License: GNU GPL v3. Third-party components: [THIRD-PARTY.md](THIRD-PARTY.md).
