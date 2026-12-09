# Setting up RoutineForge on the Galaxy S26

1. **Install the APK.** Copy `app-debug.apk` to the phone (or download it from the CI artifact),
   open it from My Files, and allow "Install unknown apps" for My Files when asked.
2. **Open RoutineForge.** A small "RoutineForge is watching N automations" notification appears;
   that is the background service.
3. **Stop One UI from killing it.** Permissions tab → "Never sleep (One UI battery)" → Allow. Also
   Settings → Battery → Background usage limits → Never sleeping apps → add RoutineForge.
4. **Add automations.** Automations tab → "Starter library" (pick what you want, delete the rest), or
   scan a QR code from the gallery with the Camera app, or paste a shared link.
5. **Grant what they need.** The Permissions tab shows each permission and how many enabled
   automations use it:
   - Show notifications, Nearby devices: normal Android prompts.
   - Do Not Disturb access, Modify system settings, Notification access, Alarms & reminders: each
     opens its Settings page; turn RoutineForge on.
   - Location (only for Wi-Fi-name triggers): allow precise location, then tap Grant again and pick
     "Allow all the time".
6. **Edit names to match your life.** Library automations assume a Bluetooth device called `Car`,
   home Wi-Fi `HOME-WIFI` and campus Wi-Fi `eduroam`. Generate your own versions on the Create tab or
   with `rf generate`.
7. **Optional: generate on the phone.** Create tab → paste an Anthropic API key (stored encrypted
   with the Android Keystore, never leaves the phone except to call the API) → describe an
   automation → review → Install.
8. **Quick-settings tiles.** Pull down the shade → edit (pencil) → drag "RoutineForge 1/2/3" in.
   The library's Lecture mode uses tile 1, Lecture mode off tile 2, Gym mode tile 3.
