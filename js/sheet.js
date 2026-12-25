/*
  sheet.js: on phones the menu covers the bottom of the screen. The down button at its top slides it away for a
  full-screen map; the "Menu" button that appears at the bottom of the map brings it back. (Both buttons are hidden
  on wide screens, where the menu sits beside the map.)
*/
{
  const panel = document.querySelector('.panel'),
    down = document.getElementById('menuDown'),
    up = document.getElementById('menuUp'),
    phone = matchMedia('(max-width: 720px)');

  const setMenu = (open) => {
    document.body.classList.toggle('menu-closed', !open);
    panel.inert = !open; // a hidden menu can't be reached by keyboard or screen reader
    up.hidden = open;
  };
  down.addEventListener('click', () => setMenu(false));
  up.addEventListener('click', () => setMenu(true));
  phone.addEventListener('change', () => setMenu(true)); // e.g. the phone was turned sideways
}
