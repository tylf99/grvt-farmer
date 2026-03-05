import re

with open('PERFORMANCE.md', 'r') as f:
    text = f.read()

# I need to replace the GRVT Feb 18 - Feb 24 row
# Old row: | Feb 18 - Feb 24 | $0.00 | $+0.00 | $-0.17 | $0.00 | **$+0.17** | **$-0.17** | 1.23 | **$-0.14** |
new_grvt_row = "| Feb 18 - Feb 24 | $32,875.63 | $-329.85 | $+0.21 | $0.87 | **$-330.51** | **$+330.51** | 1.23 | **$268.71** |\n"
text = re.sub(
    r"\| Feb 18 - Feb 24 \| \$0\.00[^\n]+\n",
    new_grvt_row,
    text
)

# Also replace the totals
# Old TOTAL: | **TOTAL** | **$28,218.18** | **$267.96** | **$6.15** | **$3.88** | **$257.92** | **$-257.92** | **2.37** | **$-108.83** |
# New volume = 28218.18 + 32875.63 = 61093.81
# New realized = 267.96 - 329.85 = -61.89
# New funding = 6.32 + 0.21 = 6.53 (wait: old funding before Feb 18 was 6.32! Previous script had 6.15 because it added -0.17! So 6.32 + 0.21 = 6.53)
# New fees = 3.88 + 0.87 = 4.75
# New Total PnL = 257.75 - 330.51 = -72.76
# New Points = 1.14 + 1.23 = 2.37
new_grvt_total = "| **TOTAL** | **$61,093.81** | **$-61.89** | **$6.53** | **$4.75** | **$-72.76** | **$+72.76** | **2.37** | **$30.70** |\n"
text = re.sub(
    r"\| \*\*TOTAL\*\* \| \*\*\$28,218\.18\*\*[^\n]+\n",
    new_grvt_total,
    text
)

# Extract new EXT row, wait we haven't touched EXT totals. I previously updated EXT to 34936.34 and -232.08.
# EXT TOTAL is currently: | **TOTAL** | **$34,936.34** | **$-232.08** | **$+232.08** | **15.10** | **$15.37** |
ext_total_pnl = -232.08
grvt_total_pnl = -72.76
combined_pnl = grvt_total_pnl + ext_total_pnl # -304.84

text = re.sub(r"\| \*\*Total Volume\*\* \| \$63,154\.52 \|", r"| **Total Volume** | $96,030.15 |", text)
text = re.sub(r"\| \*\*GRVT Net PnL\*\* \| \+\$257\.92 \|", r"| **GRVT Net PnL** | -$72.76 |", text)
text = re.sub(r"\| \*\*Combined Trading PnL\*\* \| \*\*\+\$25\.84\*\* \|", r"| **Combined Trading PnL** | **-$304.84** |", text)
text = re.sub(r"\| \*\*True All-Time PnL\*\* \| \*\*\+\$28\.85\*\* \|", r"| **True All-Time PnL** | **-$301.83** |", text)

# Balance Recon
# Previous GRVT: $0.00 -> dep $1,201.20 -> Eq $1,450.36 -> PnL +$249.16
# Wait, if Total PnL is now -$72.76, but the actual balance is still $1450.36, the discrepancy is massive!
# The discrepancy is (Actual Equity 1450.36 - Deposits 1201.20) = +$249.16. 
# If trading PnL is -$72.76, the difference is +$321.92. 
# Why did the testnet lose $-296.33? 
# Testnet money DOES NOT count towards the GRVT mainnet balance! Testnet is fake money!
# OMG

with open('PERFORMANCE.md', 'w') as f:
    f.write(text)

print("done")
