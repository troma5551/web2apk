document.getElementById('hi').onclick = () => {
  if (window.App) App.toast('It works!'); else alert('It works!');
};
