# Production helper 2.1.39

Source-only successor of 2.1.38, installed alongside earlier helpers using the disabled-first procedure documented for 2.1.37. Companion provisioning 1.0.6 binds this version. No installation or production deployment is claimed.

The canonical shared environment must pin MARKETING_RELEASE_PROFILE=production_owner and PRODUCTION_PILOT_ENABLED=true exactly once to expect anonymous /login 200 and /account 302. /account must return exactly one Location header containing https://wpcaregrid.com/login. /owner retains its existing 302 login check; every other acceptance route is unchanged. Ambiguous environment grammar fails closed; noncanonical pilot values never enable the pilot table. Receipt comparisons use the same environment-aware acceptance table.

The exact 2.1.38 predecessor binds application 61ee57f58b7cc0ffb937b7d2887059659b7f0acf, artifact 53863b24c74c88f563964ff4fba94d250a78ce95145bc2861d1c34e5af142aa2, helper artifact 27e2f25651d573610d1964adedf35b2aad04b2f4a4e9b67fae287e7c12f41df7 and sealed receipt digest 6c94d09d68dceb60b2856a329709a458d3dd2509877bed84b945f554a770f357 (deploy-305ef3ab623544b9758a-f0de632a51cf.json). There is no general predecessor fallback. Manifest pins are in deploy/release-manifests/production-deployment-helper-2.1.39.json.
