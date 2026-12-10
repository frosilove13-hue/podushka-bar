(() => {
  let installPrompt = null;
  let photoStatus = null;
  const retryPhotos = () => document.querySelectorAll("img").forEach(img => {
    if(img.complete && !img.naturalWidth && img.getAttribute("src")) {
      const source = img.getAttribute("src");
      img.removeAttribute("src");
      img.setAttribute("src", source);
    }
  });
  const showPhotos = () => document.querySelectorAll("[data-phone-photos]").forEach(el => {
    el.textContent = !photoStatus ? "Фотографии сохраняются для работы без интернета при подключении к сети." : photoStatus.complete ? `Все фотографии сохранены: ${photoStatus.done}. Можно пользоваться без интернета.` : photoStatus.failed ? `Сохранено фото: ${photoStatus.done} из ${photoStatus.total}. Подключитесь к интернету и нажмите «Загрузить фотографии», чтобы завершить.` : `Сохраняем фотографии: ${photoStatus.done} из ${photoStatus.total}…`;
  });
  const cachePhotos = () => {
    if(navigator.onLine) navigator.serviceWorker?.controller?.postMessage({type:"CACHE_PHOTOS"});
  };
  const isStandalone = () => matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;
  window.addEventListener("beforeinstallprompt", event => {
    event.preventDefault();
    installPrompt = event;
    document.querySelectorAll("[data-phone-install]").forEach(button => { button.hidden = false; });
  });
  window.addEventListener("appinstalled", () => {
    installPrompt = null;
    if(location.hash === "#install") window.renderPhoneInstall(document.getElementById("view"));
  });
  window.renderPhoneInstall = view => {
    const ios = /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
    const android = /Android/.test(navigator.userAgent);
    const installed = isStandalone();
    view.innerHTML = `<section class="phone-guide"><span class="eyebrow">Подушка · Бар</span>
      <h1>${installed ? "Приложение установлено" : "Подушка на телефоне"}</h1>
      <p>${installed ? "Вы открыли «Подушку» в отдельном окне." : "Добавьте «Подушку» на главный экран, чтобы открывать её одним нажатием."}</p>
      <button class="lb main" type="button" data-phone-install ${installPrompt && !installed ? "" : "hidden"}>Установить приложение</button>
      ${installed ? "" : ios ? '<ol><li>Откройте этот сайт в Safari.</li><li>Нажмите «Поделиться» и выберите «На экран Домой».</li><li>Нажмите «Добавить».</li></ol>' : android ? '<ol><li>Откройте этот сайт в Chrome.</li><li>В меню браузера выберите «Установить приложение» или «Добавить на главный экран».</li><li>Подтвердите установку.</li></ol>' : '<p>Откройте сайт на iPhone в Safari или на Android в Chrome. Инструкция появится здесь.</p>'}
      ${installed ? "" : '<button class="lb" type="button" data-phone-copy>Скопировать адрес сайта</button>'}
      <small>При открытии из Telegram сначала откройте сайт в браузере телефона.</small>
      <p>Меню, техкарты и энциклопедия доступны без интернета после первого открытия. Фотографии загружаются заранее, пока приложение открыто с интернетом. Для видео нужен интернет.</p>
      <p role="status" data-phone-photos></p>
      <button class="lb" type="button" data-phone-cache>Загрузить фотографии</button>
      <p>Общий прогресс сотрудников и отметки открываются через кнопку «Обучение и аттестация» в барном Telegram-боте. Для них нужны интернет и подтверждённый вход.</p>
      <p role="status" data-phone-status></p></section>`;
    showPhotos();
    navigator.serviceWorker?.controller?.postMessage({type:"PHOTO_CACHE_STATUS"});
    view.querySelector("[data-phone-cache]").addEventListener("click", cachePhotos);
    const install = view.querySelector("[data-phone-install]");
    install.addEventListener("click", async () => {
      if(!installPrompt) return;
      const prompt = installPrompt;
      installPrompt = null;
      install.hidden = true;
      try {
        await prompt.prompt();
        const choice = await prompt.userChoice;
        if(choice.outcome === "accepted") view.querySelector("[data-phone-status]").textContent = "Установка подтверждена.";
      } catch {
        view.querySelector("[data-phone-status]").textContent = "Используйте установку через меню браузера.";
      }
    });
    view.querySelector("[data-phone-copy]")?.addEventListener("click", async () => {
      const url = new URL("./#install", document.baseURI).href;
      try {
        await navigator.clipboard.writeText(url);
        view.querySelector("[data-phone-status]").textContent = "Адрес скопирован. Откройте его в браузере телефона.";
      } catch {
        view.querySelector("[data-phone-status]").textContent = url;
      }
    });
  };
  if("serviceWorker" in navigator && window.isSecureContext) {
    navigator.serviceWorker.addEventListener("message", event => {
      if(event.data?.type !== "PHOTO_CACHE_STATUS") return;
      photoStatus = event.data;
      showPhotos();
      if(photoStatus.complete) retryPhotos();
    });
    navigator.serviceWorker.addEventListener("controllerchange", () => { retryPhotos(); cachePhotos(); });
    window.addEventListener("online", () => { retryPhotos(); cachePhotos(); });
    window.addEventListener("load", () => {
      navigator.serviceWorker.register("./sw.js", {updateViaCache:"none"}).then(() => navigator.serviceWorker.ready).then(cachePhotos).catch(() => {});
    });
  }
})();
