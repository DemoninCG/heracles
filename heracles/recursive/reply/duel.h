                    if (cand == delayed) m_hist = delayed_h;
                    if (!offered && idx > q_spec_end && eligible && (ORDER_ON)) {
                        int j, pick = -1;
                        HMove a = cand, alt = MV_NONE;
                        int16_t ha = m_hist, hb = 0, cb = 0;
                        int16_t ca = reply_value(row, prior, b->sq[MV_FROM88(a)], a);
                        int32_t best = (int32_t)ha + 4L*ca;
                        offered = 1;
                        for (j = idx; j < cnt; j++) {
                            HMove q = moves[j];
                            int16_t h, c;
                            int32_t value;
                            if (q == tt_move || q == k0 || q == k1 || q == cm) continue;
                            /* X01 does not write scores in the zero partition. */
                            h = j >= q_pos_end && j < q_neg_start ? 0 : scores[j];
                            c = reply_value(row, prior, b->sq[MV_FROM88(q)], q);
                            value = (int32_t)h + 4L*c;
                            if (value <= best) continue;
                            best = value;
                            pick = j; alt = q; hb = h; cb = c;
                        }
                        if (pick >= 0) {
                            int exchange = 0;
                            DECIDE;
                            if (exchange) {
                                /* Slot priorities stay put. Pruning and LMR see
                                 * each move's own H, even after child updates. */
                                delayed = moves[pick] = a;
                                delayed_h = ha;
                                cand = moves[idx - 1] = alt;
                                m_hist = hb;
                            }
                        }
                    }
