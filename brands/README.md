# Brand images for HACS / Marketplace

Home Assistant does **not** read an integration's logo from its own repository.
Icons and logos are served from the central
[`home-assistant/brands`](https://github.com/home-assistant/brands) repository and
its CDN (`brands.home-assistant.io`), keyed by the integration **domain**
(`golmar_local`). Until the images below are merged there, HACS shows a default
placeholder — everything still works, it just has no logo.

## Files here

Staged, ready to submit (256×256 and 512×512, transparent corners):

```
custom_integrations/golmar_local/icon.png       256×256
custom_integrations/golmar_local/icon@2x.png    512×512
custom_integrations/golmar_local/logo.png       256×256
custom_integrations/golmar_local/logo@2x.png    512×512
```

## How to publish the logo

1. Fork [`home-assistant/brands`](https://github.com/home-assistant/brands).
2. Copy this folder's `custom_integrations/golmar_local/` into the fork's
   `custom_integrations/golmar_local/` (same path).
3. Open a pull request. Their CI checks the image sizes/format automatically.
4. Once merged, the logo appears in HACS / the Marketplace within a day.

The source icon is generated from `icon.svg` in this folder (a video door
station on a blue gradient); regenerate the PNGs from it if you want to tweak it.
