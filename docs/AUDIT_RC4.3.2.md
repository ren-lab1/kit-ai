# RC4.3.2 — fixed composer button slots

RC4.3.1 failed the owner’s Windows native gate with QRect(11, 418, 42, 21), after 93 offline tests passed. Its updater rolled back. The global QPushButton CSS min-height is 18px; stylesheet polishing can lower the fixed minimum, making the button layout negotiation unsafe. This is a plausible mechanism, not a measured Qt trace. RC4.3.2 removes the button from layout negotiation: a fixed-size neutral QWidget slot is laid out and the button occupies its full local rectangle. No style, animation, send or voice logic changes.

The gate checks the actual production stylesheet with the helper in both themes, in compact and expanded states, mapped button alignment, 42x42 geometry, rounded corners and existing composer/scroll contracts. It runs before the offline suite and rollback remains mandatory. Qt is unavailable in the build environment; native pass and visual acceptance are pending.
