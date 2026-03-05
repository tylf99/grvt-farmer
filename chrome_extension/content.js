
(function () {
    console.log("DNAF Manual Assist Content Script Loaded");

    // --- CONFIG & SELECTORS ---
    const SELECTORS = {
        priceInput: 'input[placeholder="Price"]',
        postOnlyLabel: 'label.style_controlContainer__2yr7L', // General container, will filter by text
        orderbookRow: '.style_row__xnfV0',
        bidPrice: '.txt-feature-green',
        askPrice: '.txt-feature-red'
    };

    // --- ENFORCEMENT LOGIC ---
    function enforcePostOnly() {
        const labels = Array.from(document.querySelectorAll('label'));
        const postOnlyLabel = labels.find(el => el.textContent.trim().includes('Post-only'));

        if (postOnlyLabel) {
            const checkbox = postOnlyLabel.querySelector('input[type="checkbox"]');
            if (checkbox && !checkbox.checked) {
                checkbox.click();
                console.log("DNAF: Enforced Post-Only (Label search)");
            }
        } else {
            // Fallback: search spans
            const spans = Array.from(document.querySelectorAll('span'));
            const postOnlySpan = spans.find(s => s.textContent.trim().includes('Post-only'));
            if (postOnlySpan) {
                const checkbox = postOnlySpan.closest('label')?.querySelector('input[type="checkbox"]');
                if (checkbox && !checkbox.checked) {
                    checkbox.click();
                    console.log("DNAF: Enforced Post-Only (Span search)");
                }
            }
        }
    }

    // --- PRICING LOGIC ---
    function getBestMakerPrice(mode, side) {
        // Determine if we are BUYING or SELLING
        // BUYING: Open Long OR Close Short
        // SELLING: Open Short OR Close Long
        const isBuying = (mode === 'OPEN' && side === 'LONG') || (mode === 'CLOSE' && side === 'SHORT');

        if (isBuying) {
            // Best Bid (Target)
            const bidEls = document.querySelectorAll(`${SELECTORS.orderbookRow} ${SELECTORS.bidPrice}`);
            if (bidEls.length > 0) {
                // Highest bid is first green
                return bidEls[0].textContent.replace(/,/g, '');
            }
        } else {
            // Best Ask (Target)
            const askEls = document.querySelectorAll(`${SELECTORS.orderbookRow} ${SELECTORS.askPrice}`);
            if (askEls.length > 0) {
                // Lowest ask is last red (closest to spread)
                // Actually on GRVT DOM check, the best ask was 70339 and it was described as red closest to center.
                // Let's take the last one in the list of reds if they are ordered descending.
                return askEls[askEls.length - 1].textContent.replace(/,/g, '');
            }
        }
        return null;
    }

    function injectPrice(price) {
        const input = document.querySelector(SELECTORS.priceInput);
        if (input) {
            input.value = price;
            // Trigger React change events
            input.dispatchEvent(new Event('input', { bubbles: true }));
            input.dispatchEvent(new Event('change', { bubbles: true }));

            // EXPLICIT ENFORCEMENT
            enforcePostOnly();

            return true;
        }
        return false;
    }

    // --- MESSAGE HANDLING ---
    chrome.runtime.onMessage.addListener((request, sender, sendResponse) => {
        if (request.action === 'INJECT_PRICE') {
            const price = getBestMakerPrice(request.mode, request.side);
            if (price) {
                const success = injectPrice(price);
                if (success) {
                    sendResponse({ success: true, price: price });
                } else {
                    sendResponse({ success: false, error: 'Could not find price input field' });
                }
            } else {
                sendResponse({ success: false, error: 'Could not find best price in orderbook' });
            }
        }
        return true;
    });

})();
