(() => {
  let installPrompt = null;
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
      <p>Меню, техкарты и энциклопедия доступны без интернета после первого открытия. Просмотренные фотографии сохраняются по мере загрузки. Для видео нужен интернет.</p>
      <p>Общий прогресс сотрудников и отметки открываются через кнопку «Обучение и аттестация» в барном Telegram-боте. Для них нужны интернет и подтверждённый вход.</p>
      <p role="status" data-phone-status></p></section>`;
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
    window.addEventListener("load", () => {
      navigator.serviceWorker.register("./sw.js").catch(() => {});
    });
  }
})();
