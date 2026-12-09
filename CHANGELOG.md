# Changelog

## [1.4.0](https://github.com/everysoftware/fastid/compare/v1.3.0...v1.4.0) (2026-12-09)


### Features

* **auth:** add RBAC roles, custom permissions, extended Requires, and token introspection ([#85](https://github.com/everysoftware/fastid/issues/85)) ([3570d97](https://github.com/everysoftware/fastid/commit/3570d97202dd52a578b137a1ced1ad1232ea785c))
* **frontend:** add Progressive Web App (PWA) support ([#71](https://github.com/everysoftware/fastid/issues/71)) ([25bf9d1](https://github.com/everysoftware/fastid/commit/25bf9d1a982fe5666ed1a6bf88cc21d5776b0eb3))
* **frontend:** add public /home page and expand privacy policy for OAuth verification ([#90](https://github.com/everysoftware/fastid/issues/90)) ([cde96d9](https://github.com/everysoftware/fastid/commit/cde96d9194cda1d3d59dfb986c539f2bd66b5786))
* **oauth:** add custom OAuth2/OIDC providers and admin providers panel ([#73](https://github.com/everysoftware/fastid/issues/73)) ([9d468c2](https://github.com/everysoftware/fastid/commit/9d468c2a8e0dabc8013683c50b048da628bf8895))
* **oauth:** automatically import user avatars from OAuth providers ([#74](https://github.com/everysoftware/fastid/issues/74)) ([8a08353](https://github.com/everysoftware/fastid/commit/8a083537a8430f6be92dff3601feda685b3b91e0))
* **oauth:** migrate Telegram login from widget to OIDC ([#72](https://github.com/everysoftware/fastid/issues/72)) ([46c72b9](https://github.com/everysoftware/fastid/commit/46c72b9af51da116a39e500dd9b36234ba880035))
* **oauth:** unify built-in/custom providers, clean up Telegram OIDC, add Pydantic claims & field mapping ([#82](https://github.com/everysoftware/fastid/issues/82)) ([3db296d](https://github.com/everysoftware/fastid/commit/3db296d28b8a44d9063851873ecacdc75a8d3e10))
* **security:** add Redis-backed rate limiting for critical auth and OTP endpoints ([#84](https://github.com/everysoftware/fastid/issues/84)) ([55fe94d](https://github.com/everysoftware/fastid/commit/55fe94ddf03ff8804c84f711034380a34ebdb8a3))
* **settings:** expose remaining runtime ENV settings (including FASTID_PUBLIC_URL) in admin ([#83](https://github.com/everysoftware/fastid/issues/83)) ([5cc663c](https://github.com/everysoftware/fastid/commit/5cc663cefc32554c9259582cf9d9f08c638f2437))
* **ui:** adapt admin panel for mobile and complete impeccable UI polish ([#76](https://github.com/everysoftware/fastid/issues/76)) ([ae91ff1](https://github.com/everysoftware/fastid/commit/ae91ff1ddccc29cc4b357245595d9c3227b79236))


### Bug Fixes

* **i18n:** add missing Russian translations for RBAC, system settings, and OAuth mappings ([#88](https://github.com/everysoftware/fastid/issues/88)) ([022be0c](https://github.com/everysoftware/fastid/commit/022be0c7c45961a85f8d3d1447f1e575609c7f51))
* render legal mailto link safely and make SMTP optional ([#68](https://github.com/everysoftware/fastid/issues/68)) ([f6df2f0](https://github.com/everysoftware/fastid/commit/f6df2f0f01b4771530f513d47512ae8abd01a98e))
* **security:** resolve OAuth, OTP, OIDC, admin default, and CodeQL alerts ([#70](https://github.com/everysoftware/fastid/issues/70)) ([fcb8681](https://github.com/everysoftware/fastid/commit/fcb8681dc123f6b84fabce748df54c0740dafd7d))

## [1.3.0](https://github.com/everysoftware/fastid/compare/v1.2.0...v1.3.0) (2026-12-08)


### Features

* **admin:** add runtime system settings, auth stages, and page backgrounds ([#66](https://github.com/everysoftware/fastid/issues/66)) ([a354020](https://github.com/everysoftware/fastid/commit/a354020c9aa44e2876a85883734aa8ff4964dff1))


### Bug Fixes

* **admin:** redirect /admin without trailing slash to /admin/ ([#64](https://github.com/everysoftware/fastid/issues/64)) ([98f2b73](https://github.com/everysoftware/fastid/commit/98f2b7396983fa346f044b49cf00005d96893e69))
* update URLs to reflect new domain for FastID service ([#67](https://github.com/everysoftware/fastid/issues/67)) ([917a5d4](https://github.com/everysoftware/fastid/commit/917a5d4c7507897d60c6644dc75c80fb622fdc02))

## [1.2.0](https://github.com/everysoftware/fastid/compare/v1.1.0...v1.2.0) (2026-12-08)


### Features

* add Passkeys (WebAuthn / FIDO2) authentication and management ([#61](https://github.com/everysoftware/fastid/issues/61)) ([4c54dc2](https://github.com/everysoftware/fastid/commit/4c54dc2ae846c82ee9f709ecf73432f334fdbe80))
* add TOTP two-factor authentication and recovery codes ([#60](https://github.com/everysoftware/fastid/issues/60)) ([471a358](https://github.com/everysoftware/fastid/commit/471a3588324dca7c853e18684269400c7787741e))
* add visual Email and Telegram template editor in admin panel ([#56](https://github.com/everysoftware/fastid/issues/56)) ([5ddd156](https://github.com/everysoftware/fastid/commit/5ddd1569b5cef0d1bd376586fb1195b4e12bb8e3))
* redesign user account, admin panel and docs landing ([#55](https://github.com/everysoftware/fastid/issues/55)) ([e1836be](https://github.com/everysoftware/fastid/commit/e1836bed9468e2abf2e84e5342a358fd7ed4d989))


### Bug Fixes

* auto-detect passkey names via AAGUID, fix Synced label, and bust static asset cache ([#63](https://github.com/everysoftware/fastid/issues/63)) ([e108800](https://github.com/everysoftware/fastid/commit/e108800a20387346b5ccf0724ddd309c286def2c))


### Performance Improvements

* **ci,tests:** speed up test suite and CI/CD pipelines ([#59](https://github.com/everysoftware/fastid/issues/59)) ([d0b452b](https://github.com/everysoftware/fastid/commit/d0b452b777945e26cc46f2ca723968d0debcbc40))

## [1.1.0](https://github.com/everysoftware/fastid/compare/v1.0.0...v1.1.0) (2026-12-07)


### Features

* default install.sh to latest release and simplify install instructions ([#53](https://github.com/everysoftware/fastid/issues/53)) ([21a4470](https://github.com/everysoftware/fastid/commit/21a44709bb2a4642ed2bfce5325c6feb22d96c06))
* redesign OAuth consent screen as an Identity Pass and preselect standard scopes ([#54](https://github.com/everysoftware/fastid/issues/54)) ([71f4448](https://github.com/everysoftware/fastid/commit/71f44487d444d7319069f407fb8844c3780eaca6))

## 1.0.0 (2026-12-07)


### Features

* 100% coverage! ([2ac97a8](https://github.com/everysoftware/fastid/commit/2ac97a80d56eed605c2f39e3a6302a87fb3a38f9))
* add .codegraph to .gitignore ([f052f17](https://github.com/everysoftware/fastid/commit/f052f170ff05e4d8474c9b608f1c7dd3852ebeb1))
* add admin views for versioning ([1428ea2](https://github.com/everysoftware/fastid/commit/1428ea2e8ab25a2220ce77fdc9b621b85cb31400))
* add bandit & codespell checkers ([2fb2282](https://github.com/everysoftware/fastid/commit/2fb228261e2554a22e7e53280980a7804a0d2fc7))
* add basic api tests ([54b8bb1](https://github.com/everysoftware/fastid/commit/54b8bb1fc6bc2f206f1f1e8832aaef8988b43591))
* add basic api tests ([2a1afb6](https://github.com/everysoftware/fastid/commit/2a1afb6582c211edccbe8f43e9034c1993fb2b8f))
* add cache tests ([cd7e29f](https://github.com/everysoftware/fastid/commit/cd7e29fa9f0ef747c811be12cbbe3172cd1562f5))
* add db tests ([50cb66d](https://github.com/everysoftware/fastid/commit/50cb66d43aea070056d4e272ddff42e7153a7461))
* add deploy workflow ([7d8c89e](https://github.com/everysoftware/fastid/commit/7d8c89e73b07b2a1bfc1f883e14229a2139c1fad))
* add deploy.yml ([088a470](https://github.com/everysoftware/fastid/commit/088a4700031ad6387cf4e3b7ec92e3ca7b669abe))
* add Docker Buildx setup to Docker Hub workflow ([c5c3a45](https://github.com/everysoftware/fastid/commit/c5c3a45b1eeb0723b68a49ae72d6db68633d77c5))
* add docker registry push ([#35](https://github.com/everysoftware/fastid/issues/35)) ([e3bc0e2](https://github.com/everysoftware/fastid/commit/e3bc0e2fefdbc2c33bf6e5b47478657d175b4854))
* add docs ([e97affb](https://github.com/everysoftware/fastid/commit/e97affb9d60263ddde1dd49872b72367c5dc9562))
* add dynamic templates ([1fd3bdf](https://github.com/everysoftware/fastid/commit/1fd3bdffe2c20f078eeba885885ec5d97c47120a))
* add dynamic templates ([efb1883](https://github.com/everysoftware/fastid/commit/efb18838d4193f32125a144c2fc406c437c26df9))
* add fastlink example to docs ([186ace2](https://github.com/everysoftware/fastid/commit/186ace24c2adbe74b6d71dc57dfd84c6c05667e0))
* add license in README.md ([afe0c46](https://github.com/everysoftware/fastid/commit/afe0c468c69403243f6100b5c5c4d26b1a71aff4))
* add logo ([212f0f6](https://github.com/everysoftware/fastid/commit/212f0f6f14240d97ecaaff32df0d265d0ee311cb))
* add logo with text ([714d65a](https://github.com/everysoftware/fastid/commit/714d65a11cdc3bb7f020d670e59ce54c3d49e19a))
* add negative tests on /profile and /apps endpoints ([22255a0](https://github.com/everysoftware/fastid/commit/22255a0a12b00950e8e516b90ba4a7ba6a67733e))
* add notification saving in db ([9988dd1](https://github.com/everysoftware/fastid/commit/9988dd1e002338bb0d658bc9e7ca2d23419454aa))
* add notification saving in db ([a808a36](https://github.com/everysoftware/fastid/commit/a808a362c3212405ee502dfdf81b4d79ec9f8cca))
* add ORM session test ([aed75df](https://github.com/everysoftware/fastid/commit/aed75df5f1fb26dab79e2c24416e0010599bee72))
* add password recovery ([31a631b](https://github.com/everysoftware/fastid/commit/31a631b0a4889af79e70fed0063d6921de512384))
* add password recovery ([49e6966](https://github.com/everysoftware/fastid/commit/49e6966ac4634dadd1f440b1827567e4ae93d6fd))
* add pyrefly package version 1.4.0 to poetry.lock and pyproject.toml ([22678e3](https://github.com/everysoftware/fastid/commit/22678e3e888c996397e88eff7f9971c94fc26fb0))
* add repository & uow tests ([62f52bf](https://github.com/everysoftware/fastid/commit/62f52bf3b6401c82b3af7a6c99692da1e693b27e))
* add repository metadata ([a3fe3fb](https://github.com/everysoftware/fastid/commit/a3fe3fb33e5499da3fd858438f94252cb65c93bd))
* add ruff rules ([b8e2054](https://github.com/everysoftware/fastid/commit/b8e205439a349f4a0ae405fa29a6f4b210617e90))
* add run tests in ci ([a74662c](https://github.com/everysoftware/fastid/commit/a74662c34070255916189b027c98f3c4e28be1d1))
* add sorting tests ([45bfaa6](https://github.com/everysoftware/fastid/commit/45bfaa6810e46b75bbf1f4dd288dc59163e741b7))
* add stairway test for migrations ([007de41](https://github.com/everysoftware/fastid/commit/007de419db366162945a8690e77021b4ec83b25d))
* add test notify otp ([4e4b3e8](https://github.com/everysoftware/fastid/commit/4e4b3e8fdd4873239cad71bc7f43f97307652af7))
* add test openid configuration ([cf65f2a](https://github.com/everysoftware/fastid/commit/cf65f2af58e5df8efb56e944d3f5ee81d7474eb7))
* add tests for authorization code grant ([e70cd19](https://github.com/everysoftware/fastid/commit/e70cd19492191d9549b2c2b2ff9cd6d647b3f592))
* add tests for webhooks ([6cc2a99](https://github.com/everysoftware/fastid/commit/6cc2a99555d130ea26b1a5d4df4a98711d5453c8))
* add tests for webhooks ([3995169](https://github.com/everysoftware/fastid/commit/39951694232f156f0e35427701ce35629c621892))
* add up-to-date test for migrations ([65a5d2c](https://github.com/everysoftware/fastid/commit/65a5d2cad05dbed47656aca3599b9e28d7d9ab91))
* add user & app api tests ([1ca5d04](https://github.com/everysoftware/fastid/commit/1ca5d04f7e92bfa37c7551bbe5d6e02db6d13020))
* add version tables ([632d6d1](https://github.com/everysoftware/fastid/commit/632d6d1468bd511098cbf9054491b355f68ea1a2))
* add versioning ([9d7fe1f](https://github.com/everysoftware/fastid/commit/9d7fe1faf29b03c89069adc8305669fd68f17349))
* add VK OAuth integration with PKCE support ([#37](https://github.com/everysoftware/fastid/issues/37)) ([2dce3d9](https://github.com/everysoftware/fastid/commit/2dce3d90c74a6a102f385a851f9d6c019811acce))
* add webhooks ([9f1d304](https://github.com/everysoftware/fastid/commit/9f1d30402d18c6358ddde4203bf096e951b1a9e6))
* add webhooks ([380b6e5](https://github.com/everysoftware/fastid/commit/380b6e5ddef89dd0d2cddcea9a6aa06a5d3189a9))
* add webhooks in openapi ([bf018da](https://github.com/everysoftware/fastid/commit/bf018daaa025f0ff16e058adfc1384a7d07c555c))
* bump deps ([9c11e49](https://github.com/everysoftware/fastid/commit/9c11e49d55681ff6552d2558713d5677462c4eaf))
* bump fastlink version ([f9fc7b8](https://github.com/everysoftware/fastid/commit/f9fc7b817b73972692351aa6b22d0cc76d185dee))
* bump fastlink version 0.1.2 -&gt; 0.1.3 ([031b74f](https://github.com/everysoftware/fastid/commit/031b74f481b931be9c06d8f44200bffe37edc328))
* code validation in change email flow ([ab8832f](https://github.com/everysoftware/fastid/commit/ab8832f7345424844cccd6026e078791ef8963fc))
* correct live demo link in README.md ([03df2f0](https://github.com/everysoftware/fastid/commit/03df2f0e734f0f70da66bf9bbce4784405d8ea7f))
* decompose on separate docker services ([#31](https://github.com/everysoftware/fastid/issues/31)) ([9add21b](https://github.com/everysoftware/fastid/commit/9add21bd697dc994317e04318532f75a13b54210))
* detail auth webhook ([24173c9](https://github.com/everysoftware/fastid/commit/24173c9c609ec1c57d1c6e880169de4f889ec39d))
* **docs:** add guide for notifications and social login ([abf4c00](https://github.com/everysoftware/fastid/commit/abf4c00e88c1d684774886066543939846a2fe2d))
* **docs:** add logo in docs ([84c649b](https://github.com/everysoftware/fastid/commit/84c649b66c61b53876b86f2a968b694eba45bc9f))
* **docs:** add overview ([a6cfd99](https://github.com/everysoftware/fastid/commit/a6cfd99ead318a0e00a7db4286809be8aee17e61))
* **examples:** add server_url from environment ([a3e9894](https://github.com/everysoftware/fastid/commit/a3e9894c6db323b17eb6ebc2df69c023c2c24fb2))
* fix multiprocess metrics ([dbcf6d2](https://github.com/everysoftware/fastid/commit/dbcf6d270fe751883504a41e4d7b52677e149100))
* implement dynamic OAuth provider management ([#39](https://github.com/everysoftware/fastid/issues/39)) ([ede2a49](https://github.com/everysoftware/fastid/commit/ede2a491fbf00cb31689e34d56cef08caeaefed1))
* implement dynamic server URL handling for JWT issuer ([#38](https://github.com/everysoftware/fastid/issues/38)) ([95c555e](https://github.com/everysoftware/fastid/commit/95c555eadee51b01ecf483f746fd185b8471022f))
* improve performance ([#36](https://github.com/everysoftware/fastid/issues/36)) ([e5e67f9](https://github.com/everysoftware/fastid/commit/e5e67f92ce2f93717d55c62dac419d355ff3aeb7))
* move to fastlink ([2004c80](https://github.com/everysoftware/fastid/commit/2004c80fe9bfce61696aeec8e88a3a2650c8877e))
* optimize tests ([a7e5240](https://github.com/everysoftware/fastid/commit/a7e524083334f640d53b510e5303b62556174a96))
* read API version from FASTID_VERSION environment variable ([8bf62dd](https://github.com/everysoftware/fastid/commit/8bf62dd53a7b0622d606164ec56308dd5dce1223))
* redesign FastID UI, OAuth consent, admin tools, and docs ([#45](https://github.com/everysoftware/fastid/issues/45)) ([ffd8af2](https://github.com/everysoftware/fastid/commit/ffd8af20d4fe41ac89d0b9b6886be4859f0e4512))
* redesign OSS site and publish versioned Compose releases ([#46](https://github.com/everysoftware/fastid/issues/46)) ([2428382](https://github.com/everysoftware/fastid/commit/24283825309b3998f89e102d361488e229ca29e4))
* refactor app file structure ([55021f2](https://github.com/everysoftware/fastid/commit/55021f2e7528bb85fa735dcab7b596dc1eb95271))
* refactor core file structure ([00522be](https://github.com/everysoftware/fastid/commit/00522bee7ebac64abd0bdc8f2baa20249e34c336))
* refactor FastID settings and update dependency groups in poetry.lock ([1bb2642](https://github.com/everysoftware/fastid/commit/1bb2642a44e73bcecb5d236e4ffdbbb2ed4c8e96))
* refactor test file structure ([c9c5214](https://github.com/everysoftware/fastid/commit/c9c5214686ba92735097219e7c4b1d12faeeb178))
* rename docker compose services ([50c736a](https://github.com/everysoftware/fastid/commit/50c736ab2e83777258ff62a72081b8335486fcea))
* rename docker compose services ([4d15346](https://github.com/everysoftware/fastid/commit/4d15346b413fc6d2f22e002b41c290b492df5670))
* update deployment command to use up-prod-obs ([5efe87c](https://github.com/everysoftware/fastid/commit/5efe87c4296f31ebfa1a2ea73f370b25eaf9d576))
* update docker compose ([#41](https://github.com/everysoftware/fastid/issues/41)) ([3ff736e](https://github.com/everysoftware/fastid/commit/3ff736e31b58197a4ca7b041f951d3c8d1348439))
* update environment variable names for notifications and observability ([67b6f63](https://github.com/everysoftware/fastid/commit/67b6f63d78eac0093798eb774ff188a2ce0edeea))
* update live demo link in README.md ([bef9bf9](https://github.com/everysoftware/fastid/commit/bef9bf960a7390d7ee2d1c6af72d3b550c989196))
* update screenshots ([d7b651b](https://github.com/everysoftware/fastid/commit/d7b651b6926b857366d2d794b78a9b956bd26d10))
* update screenshots ([203db7a](https://github.com/everysoftware/fastid/commit/203db7a82f7359368184adb2be6c18e102d0a14a))
* update screenshots ([760784f](https://github.com/everysoftware/fastid/commit/760784f51df293576a8083a0b074bfacb98bd10c))
* verify token removal after logout ([fe5dc9c](https://github.com/everysoftware/fastid/commit/fe5dc9c251c78721e7c26b93206fabf6308ee02c))
* verify token removal after logout ([6c541df](https://github.com/everysoftware/fastid/commit/6c541df9c06d6aac394f13844b877292b7366cea))


### Bug Fixes

* add debug info in ci ([9d3158c](https://github.com/everysoftware/fastid/commit/9d3158c03b7140108bdfce1d541bd4df5f7aa0e5))
* add live demo ([1320e9e](https://github.com/everysoftware/fastid/commit/1320e9ebe8cfd34a40c0f97743b9b8e523fe13e5))
* add live demo ([f531442](https://github.com/everysoftware/fastid/commit/f5314427fd6150f8b3c6231e414a9263ba22b817))
* beatify product features in README.md ([8f2d99f](https://github.com/everysoftware/fastid/commit/8f2d99fafee3c152efd95889c99ba0ef59be6fb5))
* center badges ([8a8878e](https://github.com/everysoftware/fastid/commit/8a8878e63dd1a4da2dae589c6fbb3aca4157ed1a))
* **ci:** add test bot token to ci ([3027673](https://github.com/everysoftware/fastid/commit/30276731cb172420c941d7961ed14c790bda13f4))
* **ci:** add touch .env ([e2c80f8](https://github.com/everysoftware/fastid/commit/e2c80f848d057eadd062178d5dd39e61f64d71b8))
* **ci:** enable oauth providers on ci tests ([da8a3df](https://github.com/everysoftware/fastid/commit/da8a3df38cfe907c0c13fe6af237295e7738c653))
* **ci:** fix env vars ([1746c06](https://github.com/everysoftware/fastid/commit/1746c06b36603a75d798624647b870c006ac38f0))
* **ci:** fix pr branches in ci ([23612be](https://github.com/everysoftware/fastid/commit/23612be2bf2e6f56a79e7f8564e55844b3e00db6))
* **ci:** fix smokeshow upload dir ([5b1b669](https://github.com/everysoftware/fastid/commit/5b1b6697f1cce90fe4a3c9df96bfae462fe991c1))
* **ci:** github services -&gt; docker compose ([21459d2](https://github.com/everysoftware/fastid/commit/21459d277efb0249c7e86cea71890ee32f1b3ece))
* **ci:** make docker env vars global ([4b8854d](https://github.com/everysoftware/fastid/commit/4b8854d815a6c7d4cdae25f3acac3c65eaa8724b))
* connection management and concurrenct OAuth client validation ([#44](https://github.com/everysoftware/fastid/issues/44)) ([d0325ae](https://github.com/everysoftware/fastid/commit/d0325ae84ce0d2f73ea18d4e78e829636e998764))
* **docs:** fix docs requirements ([729c52e](https://github.com/everysoftware/fastid/commit/729c52e41a7c3594f3ea3b5693ef908c2f04a201))
* **docs:** fix excess titles ([8f1c316](https://github.com/everysoftware/fastid/commit/8f1c3160c3ac171fc4c23c76dc4b5c6a42598b62))
* **docs:** fix logo link ([7ed3f4a](https://github.com/everysoftware/fastid/commit/7ed3f4a05821062edd5cf925cb5d2e232018c6fc))
* **docs:** fix user guide title ([7281415](https://github.com/everysoftware/fastid/commit/7281415bde0e0d67c387077a86dac5b1f2978926))
* fix .env.example ([fd9e369](https://github.com/everysoftware/fastid/commit/fd9e3698faef09a3a6ed401c41c93d068d416ee6))
* fix "Invalid bot username" on telegram redirect page ([569bae3](https://github.com/everysoftware/fastid/commit/569bae3ec75da7b59262e70936fb7556f2bee1f7))
* fix bcrypt version ([ca8f7cf](https://github.com/everysoftware/fastid/commit/ca8f7cf51e0285ff43c0faa3fb22c26384094cf2))
* fix db dialect in ci ([b64c255](https://github.com/everysoftware/fastid/commit/b64c25508b2e0d54b957e45651791bb2bbf91cd6))
* fix docs deps ([c4d1467](https://github.com/everysoftware/fastid/commit/c4d14671541a7cc72ed10f6ef48efb7b524b394c))
* fix fastlink example ([a906b58](https://github.com/everysoftware/fastid/commit/a906b585216d10cdee1f89898247907793ca5564))
* fix float auth_date in telegram callback mock ([e5d9557](https://github.com/everysoftware/fastid/commit/e5d955769fb8d0e1f993a10be19ffcc69dade5e9))
* fix lifespan tasks ([bf1d102](https://github.com/everysoftware/fastid/commit/bf1d102432000cb458e63e732b7fea927431611f))
* fix Makefile ([e64d48a](https://github.com/everysoftware/fastid/commit/e64d48afb8abb5fe31945fd3f7c90a553f28b8df))
* fix missing base_url ([358a798](https://github.com/everysoftware/fastid/commit/358a798bb72ff8c86453b2961caab344c26dbd93))
* fix non-existing "id_token" scope ([54ea97d](https://github.com/everysoftware/fastid/commit/54ea97df46811b3bd245338443db760e496553eb))
* fix root_path in admin_app ([#33](https://github.com/everysoftware/fastid/issues/33)) ([0af31df](https://github.com/everysoftware/fastid/commit/0af31df48fac070df405afa99c3448756af147c4))
* fix security issues ([71fbd87](https://github.com/everysoftware/fastid/commit/71fbd871ed3bcf33a25615cbbb40636a5103a45b))
* fix smokeshow directory ([807888c](https://github.com/everysoftware/fastid/commit/807888ceb57daa62ee5166b79cfa06ff5470290b))
* fix telegram redirect test ([eb7c3b3](https://github.com/everysoftware/fastid/commit/eb7c3b3d7172837734614d7eb0facc9b2affa8da))
* fix test pipeline ([320d36d](https://github.com/everysoftware/fastid/commit/320d36da83d26aaaeac1dcaa8ed888c06a5a936e))
* fix test.yml ([3320fcc](https://github.com/everysoftware/fastid/commit/3320fcc522b61d75c653799dd6a47f193171a5a0))
* fix test.yml ([39cb933](https://github.com/everysoftware/fastid/commit/39cb933b9e44d5b11bd2e3e688ee678ef07b7c89))
* fix tests ([ec9760a](https://github.com/everysoftware/fastid/commit/ec9760a2fb1e7ce86fe8508767f057eb6afc1bac))
* fix useless base_url in admin_app ([#32](https://github.com/everysoftware/fastid/issues/32)) ([d1a36ed](https://github.com/everysoftware/fastid/commit/d1a36eda753a45db4cb14d12ccdb8b58b40d280a))
* fix uvicorn-worker version ([0391db8](https://github.com/everysoftware/fastid/commit/0391db8137f31657195ae6b0966fb9b593c1fbc8))
* format by ruff ([1a15ebd](https://github.com/everysoftware/fastid/commit/1a15ebd8075a3514341639ec4042ad417d121b2a))
* refactor notification & oauth clients ([f70b563](https://github.com/everysoftware/fastid/commit/f70b5638124d808adf165d090f78d6694a946801))
* remove unnecessary field in BaseView ([1990ce1](https://github.com/everysoftware/fastid/commit/1990ce185977c3baecc92d491dc7f19e036b68bd))
* shorter features in README.md ([fdcc131](https://github.com/everysoftware/fastid/commit/fdcc13143ec5dd19e2af0298be3c316632bfeeac))
* update ruff rules ([f983cc3](https://github.com/everysoftware/fastid/commit/f983cc3f1d2284671ed71238c461ac84b101acb5))
