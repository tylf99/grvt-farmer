import axios from 'axios';
import * as dotenv from 'dotenv';
import pLimit from 'p-limit';
import * as fs from 'fs';
import * as path from 'path';

// Load environment variables
dotenv.config();

const FUNDING_API_URL = 'https://market-data.grvt.io/lite/v1/live_funding_rate_comparison';
const TICKER_API_URL = 'https://market-data.grvt.io/full/v1/ticker';

const INSTRUMENTS = [
    'BTC_USDT_Perp',
    'ETH_USDT_Perp',
    'BERA_USDT_Perp',
    'SOL_USDT_Perp',
    'PUMP_USDT_Perp',
    'KPEPE_USDT_Perp',
    'BLESS_USDT_Perp',
    'MON_USDT_Perp'
];

// Constants
const MAX_RETRIES = 3;
const MAX_CONCURRENCY = 10;
const limit = pLimit(MAX_CONCURRENCY);

interface FundingItem {
    i: string;       // instrument
    fi: number;      // interval in hours
    fr: { e: string; fr: number }[]; // rates
}

interface FundingResponse {
    e: FundingItem[];
}

interface TickerResult {
    mark_price: string;
    event_time?: string;
    timestamp?: string;
}

interface TickerResponse {
    result?: TickerResult;
    mark_price?: string;
    event_time?: string;
    timestamp?: string;
}

interface ProcessedRate {
    instrument: string;
    base: string;
    quote: string;
    funding_rate_raw: number;
    interval_hours: number;
    daily_rate: number;
    annualized_rate: number;
    mark_price: string;
    timestamp: string;
}

interface OutputMetadata {
    fetched_at: string;
    platform: string;
    network: string;
    count: number;
    source: string;
}

interface OutputData {
    metadata: OutputMetadata;
    data: any[]; // Specifically formatted for user request
}

// Helper to parse instrument name
function parseInstrument(instrument: string) {
    const parts = instrument.split('_');
    return { base: parts[0], quote: parts[1] };
}

async function fetchFundingData(attempt = 1): Promise<FundingResponse | null> {
    try {
        const response = await axios.post(FUNDING_API_URL, {}, {
            headers: { 'Content-Type': 'application/json' }
        });
        return response.data;
    } catch (error: any) {
        if (attempt <= MAX_RETRIES) {
            console.warn(`[Retry ${attempt}/${MAX_RETRIES}] Funding API fail: ${error.message}`);
            await new Promise(r => setTimeout(r, Math.pow(2, attempt) * 1000));
            return fetchFundingData(attempt + 1);
        }
        console.error(`[Error] Failed to fetch funding data after ${MAX_RETRIES} attempts: ${error.message}`);
        return null;
    }
}

async function fetchMarkPrice(instrument: string, attempt = 1): Promise<{ price: string; time: string }> {
    try {
        const response = await axios.post(TICKER_API_URL, { instrument }, {
            headers: { 'Content-Type': 'application/json' }
        });
        const data: TickerResponse = response.data;
        const result: TickerResult = data.result || (data as any);
        return {
            price: result.mark_price || '0',
            time: result.event_time || result.timestamp || '0'
        };
    } catch (error: any) {
        if (attempt <= MAX_RETRIES) {
            console.warn(`[Retry ${attempt}/${MAX_RETRIES}] Failed to fetch mark price for ${instrument}: ${error.message}. Retrying in ${Math.pow(2, attempt) * 1000}ms...`);
            await new Promise(r => setTimeout(r, Math.pow(2, attempt) * 1000));
            return fetchMarkPrice(instrument, attempt + 1);
        }
        console.error(`[Error] Failed to fetch mark price for ${instrument} after ${MAX_RETRIES} attempts: ${error.message}`);
        return { price: '0', time: '0' };
    }
}

async function main() {
    console.log('Fetching robust funding data from GRVT...');

    const fundingData = await fetchFundingData();
    if (!fundingData || !fundingData.e) {
        console.error('[Error] Could not fetch funding data.');
        process.exit(1);
    }

    const targetFundingItems = fundingData.e.filter(item => INSTRUMENTS.includes(item.i));
    const timestamp = new Date().toISOString();

    const results = await Promise.all(targetFundingItems.map(item => limit(async () => {
        const grvtRateEntry = item.fr.find(r => r.e === 'grvt');
        if (!grvtRateEntry) {
            console.warn(`[Warn] No GRVT rate found for ${item.i}`);
            return null;
        }

        const ticker = await fetchMarkPrice(item.i);
        const { base, quote } = parseInstrument(item.i);

        const rateVal = grvtRateEntry.fr; // This is the interval rate
        const intervalHours = item.fi;

        // Annualization calculation: 
        // Rate is per interval.
        // Daily Rate = Rate * (24 / intervalHours)
        // Annual Rate = Daily Rate * 365
        const dailyRate = rateVal * (24 / intervalHours);
        const annualizedRate = dailyRate * 365;

        return {
            instrument: item.i,
            base,
            quote,
            funding_rate_raw: rateVal,
            interval_hours: intervalHours,
            daily_rate: dailyRate,
            annualized_rate: annualizedRate,
            mark_price: ticker.price,
            timestamp: ticker.time !== '0' ? ticker.time : timestamp // Use ticker timestamp if available, otherwise current
        };
    })));

    const validResults = results.filter((r): r is NonNullable<typeof r> => r !== null);

    if (validResults.length === 0) {
        console.error('[Error] Failed to process any valid funding rates.');
        process.exit(1);
    }

    // Sort by instrument name
    validResults.sort((a, b) => a.instrument.localeCompare(b.instrument));

    // Console Output
    console.table(validResults.map(r => ({
        Instrument: r.instrument,
        'Interval': `${r.interval_hours}h`,
        'Raw Rate': r.funding_rate_raw.toFixed(4) + '%', // Display as percentage
        'Daily': r.daily_rate.toFixed(4) + '%', // Display as percentage
        'Annualized': r.annualized_rate.toFixed(4) + '%', // Display as percentage
        'Mark Price': r.mark_price
    })));

    console.log('');
    for (const r of validResults) {
        console.log(`✓ ${r.instrument} (${r.interval_hours}h): ${r.annualized_rate.toFixed(4)}% annualized @ ${r.mark_price}`);
    }

    // JSON Output
    const output: OutputData = {
        metadata: {
            fetched_at: timestamp,
            platform: 'GRVT',
            network: process.env.ENV || 'mainnet',
            count: validResults.length,
            source: FUNDING_API_URL
        },
        data: validResults.map(r => ({
            instrument: r.instrument,
            base: r.base,
            quote: r.quote,
            funding_rate_raw: r.funding_rate_raw,
            funding_rate_raw_pct: r.funding_rate_raw.toFixed(4) + '%',
            interval_hours: r.interval_hours,
            daily_rate: parseFloat(r.daily_rate.toFixed(8)), // More precision for raw numbers
            daily_rate_pct: r.daily_rate.toFixed(4) + '%',
            annualized_rate: parseFloat(r.annualized_rate.toFixed(8)), // More precision for raw numbers
            annualized_rate_pct: r.annualized_rate.toFixed(4) + '%',
            mark_price: r.mark_price,
            timestamp: r.timestamp
        }))
    };

    const filename = `funding_rates_${timestamp.replace(/[:.]/g, '-')}.json`;
    fs.writeFileSync(path.join(__dirname, filename), JSON.stringify(output, null, 2));
    console.log(`\nResults saved to ${filename}`);
}

main().catch(err => {
    console.error('Unhandled error:', err);
    process.exit(1);
});
