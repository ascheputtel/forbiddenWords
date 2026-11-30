# Rechts- und Supportseiten auf Hetzner

## Öffentliche URLs

| Sprache | Impressum | Datenschutzerklärung | Support |
| --- | --- | --- | --- |
| Deutsch | [Impressum](https://foxley.eu/nogo/impressum.html) | [Datenschutzerklärung](https://foxley.eu/nogo/datenschutz.html) | [Support](https://foxley.eu/nogo/support.html) |
| English | [Legal notice](https://foxley.eu/nogo/impressum-en.html) | [Privacy policy](https://foxley.eu/nogo/datenschutz-en.html) | [Support](https://foxley.eu/nogo/support-en.html) |
| Français | [Mentions légales](https://foxley.eu/nogo/impressum-fr.html) | [Politique de confidentialité](https://foxley.eu/nogo/datenschutz-fr.html) | [Assistance](https://foxley.eu/nogo/support-fr.html) |
| Español | [Aviso legal](https://foxley.eu/nogo/impressum-es.html) | [Política de privacidad](https://foxley.eu/nogo/datenschutz-es.html) | [Ayuda](https://foxley.eu/nogo/support-es.html) |
| Italiano | [Note legali](https://foxley.eu/nogo/impressum-it.html) | [Informativa sulla privacy](https://foxley.eu/nogo/datenschutz-it.html) | [Assistenza](https://foxley.eu/nogo/support-it.html) |

Die Quelldateien liegen unter `web/`. Das Deploy-Skript überträgt die Rechts- und Supportseiten und `legal.css` per rsync und SSH. SSH-Ziel und Port stammen von der RTFM-Website.

## Vorbereitung in konsoleH

1. Das Deployment-Ziel in `store/deploy.env` ist `public_html/foxley/nogo`. Öffentliche Zugriffe auf `/nogo/` sollen diesen Ordner erreichen.
2. Für App und App Store die HTTPS-Adressen mit gültigem Zertifikat verwenden. [Hetzner-Anleitung](https://docs.hetzner.com/managed/ssl/ssl-guide/)
3. Für `foxley.eu` die im Datenschutztext genannten sieben Tage für Zugriffs- und Fehlerprotokolle kontrollieren oder einstellen. Prüfen, ob der bestehende Auftragsverarbeitungsvertrag den Webspace abdeckt. [Hetzner zur Accountwartung](https://docs.hetzner.com/de/managed/administration-on-konsoleh/account-maintenance/)
4. Im Impressum den zweiten schnellen Kontaktweg bestätigen und ergänzen, etwa eine Telefonnummer oder ein betreutes Kontaktformular. RTFM nennt nur die E-Mail-Adresse. [§ 5 DDG](https://www.gesetze-im-internet.de/ddg/__5.html), [EuGH C-298/07](https://eur-lex.europa.eu/legal-content/DE/TXT/?uri=CELEX:62007CJ0298)

## Veröffentlichung

Die lokale `store/deploy.env` enthält SSH-Ziel, Port und Upload-Verzeichnis. Als Vorlage dient [deploy.env.example](deploy.env.example). Wenn der Ordner in konsoleH anders heißt, `DIR` vor dem Probelauf anpassen. Das Startverzeichnis muss bereits existieren.

```sh
tools/deploy_legal.sh --check
tools/deploy_legal.sh --dry-run
tools/deploy_legal.sh --apply
for file in $(tools/deploy_legal.sh --check); do
  curl -fsSI "https://foxley.eu/nogo/${file##*/}"
done
```

Die App verwendet die URLs der Rechtsseiten aus `LINKS` in `src/game.html` passend zur gewählten Sprache. Die Rechtsseiten verlinken die jeweiligen Supportseiten. Bei einer Änderung der App-Links `python3 tools/build.py` ausführen. Für die Einreichung in App Store Connect die jeweilige Datenschutz- und Support-URL pro Sprache hinterlegen. [Apple zu Datenschutz-URLs](https://developer.apple.com/help/app-store-connect/manage-app-information/manage-app-privacy/), [Apple zu Support-URLs](https://developer.apple.com/help/app-store-connect/reference/app-information/platform-version-information)
