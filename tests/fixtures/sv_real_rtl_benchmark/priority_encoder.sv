// B3E synthetic fixture — priority_encoder.sv
//
// 8-bit synthetic priority encoder. Combinational; outputs the index of the
// LSB-most set bit in `req_i`, plus a valid bit. Used to exercise unique
// case + apostrophe literals + 'h/'d patterns on a small purely-combinational
// design (complements simple_fsm and simple_fifo which are sequential).
//
// This is a written-from-scratch synthetic — not derived from any vendor
// RTL. Marked module_type=synthetic in the cohort.

module priority_encoder #(
  parameter int unsigned WIDTH = 8
) (
  input  logic [WIDTH-1:0] req_i,
  output logic [$clog2(WIDTH)-1:0] idx_o,
  output logic                     valid_o
);

  always_comb begin
    valid_o = |req_i;
    idx_o   = '0;
    unique case (1'b1)
      req_i[0]: idx_o = 3'd0;
      req_i[1]: idx_o = 3'd1;
      req_i[2]: idx_o = 3'd2;
      req_i[3]: idx_o = 3'd3;
      req_i[4]: idx_o = 3'd4;
      req_i[5]: idx_o = 3'd5;
      req_i[6]: idx_o = 3'd6;
      req_i[7]: idx_o = 3'd7;
      default:  idx_o = '0;
    endcase
  end

endmodule
