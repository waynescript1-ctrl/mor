//! mor-vk: open the shielded outputs of ONE raw transaction with a viewing key, locally.
//!
//!   mor-vk --net test --ufvk <uview...> --tx <raw-tx-hex | @file>
//!   mor-vk --net test --stdin          (first line the viewing key, second line the raw tx hex)
//!
//! Prints JSON: the txid computed from the bytes (so the caller can check that the source
//! gave the transaction it asked for), and every Sapling output and Orchard / Ironwood action
//! this key opens, either as received (incoming viewing key) or as sent (outgoing viewing key),
//! with value and the full 512-byte memo in hex. No wallet, no sync, no network: the key and
//! the transaction stay on this machine. Note decryption checks the note commitment, so a memo
//! that does not belong to the output's commitment is never returned.

use anyhow::{anyhow, bail, Context, Result};
use orchard::note_encryption::{DomainVersion, IronwoodVersion, NoteEncryptionDomain, OrchardVersion};
use orchard::Action;
use sapling::note_encryption::{SaplingDomain, Zip212Enforcement};
use serde::Serialize;
use zcash_keys::keys::UnifiedFullViewingKey;
use zcash_note_encryption::{try_note_decryption, try_output_recovery_with_ovk};
use zcash_primitives::transaction::Transaction;
use zcash_protocol::consensus::{BranchId, Network};

#[derive(Serialize)]
struct Hit {
    pool: &'static str,
    index: usize,
    /// "received": opened with the incoming viewing key (the output pays this wallet);
    /// "sent": opened with the outgoing viewing key (out_ciphertext under this wallet's ovk).
    how: &'static str,
    scope: &'static str,
    value_zat: u64,
    memo_hex: String,
}

#[derive(Serialize)]
struct Report {
    txid: String,
    version: u32,
    sapling_outputs: usize,
    orchard_actions: usize,
    ironwood_actions: usize,
    has_sapling_key: bool,
    has_orchard_key: bool,
    hits: Vec<Hit>,
}

const SCOPES: [(zip32::Scope, &str); 2] = [(zip32::Scope::External, "external"), (zip32::Scope::Internal, "internal")];

fn actions<'a, V: DomainVersion, T: 'a>(
    acts: impl IntoIterator<Item = &'a Action<T>>,
    fvk: &orchard::keys::FullViewingKey,
    pool: &'static str,
    hits: &mut Vec<Hit>,
) {
    for (index, action) in acts.into_iter().enumerate() {
        let domain = NoteEncryptionDomain::<V>::for_action(action);
        for (scope, name) in SCOPES {
            let ivk = orchard::keys::PreparedIncomingViewingKey::new(&fvk.to_ivk(scope));
            if let Some((note, _to, memo)) = try_note_decryption(&domain, &ivk, action) {
                hits.push(Hit { pool, index, how: "received", scope: name, value_zat: note.value().inner(), memo_hex: hex::encode(memo) });
            }
        }
        for (scope, name) in SCOPES {
            let ovk = fvk.to_ovk(scope);
            if let Some((note, _to, memo)) = try_output_recovery_with_ovk(
                &domain,
                &ovk,
                action,
                action.cv_net(),
                &action.encrypted_note().out_ciphertext,
            ) {
                hits.push(Hit { pool, index, how: "sent", scope: name, value_zat: note.value().inner(), memo_hex: hex::encode(memo) });
                break;
            }
        }
    }
}

fn run(net: Network, ufvk: &str, raw_hex: &str) -> Result<Report> {
    let ufvk = UnifiedFullViewingKey::decode(&net, ufvk.trim())
        .map_err(|e| anyhow!("the viewing key could not be read for this network: {e}"))?;
    let bytes = hex::decode(raw_hex.trim()).map_err(|_| anyhow!("the raw transaction must be hex"))?;
    let tx = Transaction::read(&bytes[..], BranchId::Nu6_3).context("the raw transaction could not be parsed")?;
    let mut hits = Vec::new();
    let mut report = Report {
        txid: tx.txid().to_string(),
        version: tx.version().header() & 0x7fff_ffff,
        sapling_outputs: tx.sapling_bundle().map_or(0, |b| b.shielded_outputs().len()),
        orchard_actions: tx.orchard_bundle().map_or(0, |b| b.actions().len()),
        ironwood_actions: tx.ironwood_bundle().map_or(0, |b| b.actions().len()),
        has_sapling_key: ufvk.sapling().is_some(),
        has_orchard_key: ufvk.orchard().is_some(),
        hits: vec![],
    };
    if let (Some(bundle), Some(dfvk)) = (tx.sapling_bundle(), ufvk.sapling()) {
        let domain = SaplingDomain::new(Zip212Enforcement::On);
        for (index, out) in bundle.shielded_outputs().iter().enumerate() {
            for (scope, name) in SCOPES {
                let ivk = sapling::keys::PreparedIncomingViewingKey::new(&dfvk.to_ivk(scope));
                if let Some((note, _to, memo)) = try_note_decryption(&domain, &ivk, out) {
                    hits.push(Hit { pool: "sapling", index, how: "received", scope: name, value_zat: note.value().inner(), memo_hex: hex::encode(memo) });
                }
            }
            for (scope, name) in SCOPES {
                let ovk = dfvk.to_ovk(scope);
                if let Some((note, _to, memo)) = try_output_recovery_with_ovk(&domain, &ovk, out, out.cv(), out.out_ciphertext()) {
                    hits.push(Hit { pool: "sapling", index, how: "sent", scope: name, value_zat: note.value().inner(), memo_hex: hex::encode(memo) });
                    break;
                }
            }
        }
    }
    if let Some(fvk) = ufvk.orchard() {
        if let Some(b) = tx.orchard_bundle() {
            actions::<OrchardVersion, _>(b.actions().iter(), fvk, "orchard", &mut hits);
        }
        if let Some(b) = tx.ironwood_bundle() {
            actions::<IronwoodVersion, _>(b.actions().iter(), fvk, "ironwood", &mut hits);
        }
    }
    report.hits = hits;
    Ok(report)
}

fn main() -> Result<()> {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let mut net = Network::TestNetwork;
    let (mut ufvk, mut tx) = (None, None);
    let mut it = args.iter();
    while let Some(k) = it.next() {
        if k == "--stdin" {
            let mut s = String::new();
            std::io::Read::read_to_string(&mut std::io::stdin(), &mut s).context("reading stdin")?;
            let mut lines = s.lines().map(str::trim).filter(|l| !l.is_empty());
            ufvk = lines.next().map(String::from);
            tx = lines.next().map(String::from);
            continue;
        }
        let v = it.next().ok_or_else(|| anyhow!("{k} needs a value"))?;
        let v = match v.strip_prefix('@') {
            Some(p) => std::fs::read_to_string(p).with_context(|| format!("reading {p}"))?,
            None => v.clone(),
        };
        match k.as_str() {
            "--net" => {
                net = match v.as_str() {
                    "test" => Network::TestNetwork,
                    "main" => Network::MainNetwork,
                    o => bail!("unknown network {o}"),
                }
            }
            "--ufvk" => ufvk = Some(v),
            "--tx" => tx = Some(v),
            o => bail!("unknown argument {o}"),
        }
    }
    let ufvk = ufvk.ok_or_else(|| anyhow!("missing --ufvk"))?;
    let tx = tx.ok_or_else(|| anyhow!("missing --tx"))?;
    println!("{}", serde_json::to_string_pretty(&run(net, &ufvk, &tx)?)?);
    Ok(())
}
