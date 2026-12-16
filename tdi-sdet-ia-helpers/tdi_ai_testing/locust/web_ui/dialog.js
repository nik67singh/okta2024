function confirmDialog(message, opts) {
  opts = opts || {};
  return new Promise(function(resolve) {
    const overlay = document.createElement('div');
    overlay.className = 'dialog-overlay';

    const box = document.createElement('div');
    box.className = 'dialog-box';

    const msg = document.createElement('p');
    msg.className = 'dialog-message';
    msg.textContent = message;

    const actions = document.createElement('div');
    actions.className = 'dialog-actions';

    const cancelBtn = document.createElement('button');
    cancelBtn.type = 'button';
    cancelBtn.className = 'add-row-btn';
    cancelBtn.textContent = opts.cancelText || 'Cancel';

    const confirmBtn = document.createElement('button');
    confirmBtn.type = 'button';
    confirmBtn.className = 'add-row-btn danger-btn';
    confirmBtn.textContent = opts.confirmText || 'Confirm';

    function close(result) {
      overlay.remove();
      document.removeEventListener('keydown', onKeydown);
      resolve(result);
    }
    function onKeydown(e) {
      if (e.key === 'Escape') close(false);
    }

    cancelBtn.addEventListener('click', function() { close(false); });
    confirmBtn.addEventListener('click', function() { close(true); });
    overlay.addEventListener('click', function(e) { if (e.target === overlay) close(false); });
    document.addEventListener('keydown', onKeydown);

    actions.appendChild(cancelBtn);
    actions.appendChild(confirmBtn);
    box.appendChild(msg);
    box.appendChild(actions);
    overlay.appendChild(box);
    document.body.appendChild(overlay);
    cancelBtn.focus();
  });
}

function alertDialog(message, opts) {
  opts = opts || {};
  return new Promise(function(resolve) {
    const overlay = document.createElement('div');
    overlay.className = 'dialog-overlay';

    const box = document.createElement('div');
    box.className = 'dialog-box';

    const msg = document.createElement('p');
    msg.className = 'dialog-message';
    msg.textContent = message;

    const actions = document.createElement('div');
    actions.className = 'dialog-actions';

    const okBtn = document.createElement('button');
    okBtn.type = 'button';
    okBtn.className = 'add-row-btn';
    okBtn.textContent = opts.okText || 'OK';

    function close() {
      overlay.remove();
      document.removeEventListener('keydown', onKeydown);
      resolve();
    }
    function onKeydown(e) {
      if (e.key === 'Escape' || e.key === 'Enter') close();
    }

    okBtn.addEventListener('click', close);
    overlay.addEventListener('click', function(e) { if (e.target === overlay) close(); });
    document.addEventListener('keydown', onKeydown);

    actions.appendChild(okBtn);
    box.appendChild(msg);
    box.appendChild(actions);
    overlay.appendChild(box);
    document.body.appendChild(overlay);
    okBtn.focus();
  });
}