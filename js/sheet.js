/*
  sheet.js: on phones the menu covers the bottom of the screen. The down button at its top slides it away, leaving
  only the map and the small up button that brings the menu back. (Both buttons are hidden on wide screens, where the
  menu sits beside the map.)
*/
{
  const panel = document.querySelector('.panel'),
    up = document.getElementById('menuUp');

  const setMenu = (open) => {
    document.body.classList.toggle('menu-closed', !open); // the stylesheet does the hiding
    panel.inert = !open; // a hidden menu can't be reached by keyboard or screen reader
    up.hidden = open;
    document.getElementById('tip').style.display = 'none';
  };
  document.getElementById('menuDown').addEventListener('click', () => setMenu(false));
  up.addEventListener('click', () => setMenu(true));
  matchMedia('(max-width: 720px)').addEventListener('change', () => setMenu(true)); // e.g. the phone was turned
}
