/* ================================================================
   FAS Sales Tracker – main.js
   ================================================================ */

document.addEventListener('DOMContentLoaded', () => {

  // Auto-dismiss flash alerts after 5 seconds
  document.querySelectorAll('.alert.alert-dismissible').forEach(alert => {
    setTimeout(() => {
      const bsAlert = bootstrap.Alert.getOrCreateInstance(alert);
      if (bsAlert) bsAlert.close();
    }, 5000);
  });

  // Format currency inputs on blur (e.g. 1500 → 1500.00)
  document.querySelectorAll('input[name="cash_collected"], input[name*="cash_"]').forEach(input => {
    input.addEventListener('blur', () => {
      const val = parseFloat(input.value);
      if (!isNaN(val)) input.value = val.toFixed(2);
    });
  });

  // Prevent future dates from being selected in log date input
  const logDateInput = document.querySelector('input[name="log_date"]');
  if (logDateInput) {
    const today = new Date().toISOString().split('T')[0];
    logDateInput.setAttribute('max', today);
  }

  // Highlight current nav link based on path
  const path = window.location.pathname;
  document.querySelectorAll('#mainNav .nav-link').forEach(link => {
    if (link.getAttribute('href') === path) {
      link.classList.add('active');
    }
  });

});
